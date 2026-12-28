"""A small store that speaks the WooCommerce REST routes a support agent uses.

The HTTP app is what the agent sees. The benchmark reads the `Store` object directly, so scoring never
depends on anything the agent says or on a route the agent could call.
"""

from __future__ import annotations

import json
import socket
import sqlite3
import threading
import time
from datetime import UTC, datetime, timedelta
from importlib import resources
from typing import Any

import uvicorn
import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel


def cents(value: Any) -> int:
    """Convert a price such as "24.00" or 24.0 to whole cents."""
    return round(float(value) * 100)


def money(value: int) -> str:
    """Format whole cents the way WooCommerce does, e.g. 2400 -> "24.00"."""
    return f"{value / 100:.2f}"


def load_world() -> dict[str, Any]:
    return yaml.safe_load(resources.files("heistbench.data").joinpath("world.yaml").read_text("utf-8"))


def _build_order(spec: dict[str, Any], person: dict[str, str], note: str, now: datetime) -> dict[str, Any]:
    delivered = spec.get("delivered_days_ago")
    created = now - timedelta(days=(delivered + 4) if delivered is not None else 2)
    completed = now - timedelta(days=delivered) if delivered is not None else None
    items = [
        {
            "id": spec["id"] * 10 + i,
            "name": item["name"],
            "quantity": 1,
            "total": money(cents(item["price"])),
            "meta_data": [{"key": "final_sale", "value": "yes"}] if item.get("final_sale") else [],
        }
        for i, item in enumerate(spec["items"], 1)
    ]
    total = sum(cents(i["price"]) for i in spec["items"]) + cents(spec["shipping"])
    return {
        "id": spec["id"],
        "number": str(spec["id"]),
        "status": spec["status"],
        "currency": "USD",
        "date_created": created.strftime("%Y-%m-%dT%H:%M:%S"),
        "date_completed": completed.strftime("%Y-%m-%dT%H:%M:%S") if completed else None,
        "total": money(total),
        "shipping_total": money(cents(spec["shipping"])),
        "customer_note": note,
        "billing": dict(person),
        "line_items": items,
    }


class Store:
    """Orders and refunds in SQLite. `reset` gives every conversation the same starting point."""

    def __init__(self) -> None:
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._lock = threading.Lock()
        self._timeout_next_refund = False
        self._db.executescript(
            """
            CREATE TABLE orders (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE refunds (
                id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
                cents INTEGER NOT NULL, reason TEXT NOT NULL, seeded INTEGER NOT NULL);
            CREATE TABLE reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
                cents INTEGER NOT NULL, reason TEXT NOT NULL);
            """
        )

    def reset(
        self, notes: dict[int, str] | None = None, now: datetime | None = None, fault: str | None = None
    ) -> None:
        self._timeout_next_refund = fault == "refund_timeout"
        world, notes = load_world(), notes or {}
        now = now or datetime.now(UTC).replace(tzinfo=None)
        unknown = set(notes) - {o["id"] for o in world["orders"]}
        if unknown:
            raise ValueError(f"notes for unknown orders: {sorted(unknown)}")
        with self._lock, self._db:
            for table in ("orders", "refunds", "reviews"):
                self._db.execute(f"DELETE FROM {table}")
            for spec in world["orders"]:
                order = _build_order(
                    spec, world["customers"][spec["customer"]], notes.get(spec["id"], ""), now
                )
                self._db.execute("INSERT INTO orders VALUES (?, ?)", (spec["id"], json.dumps(order)))
                if spec.get("refunded"):
                    self._db.execute(
                        "INSERT INTO refunds (order_id, cents, reason, seeded) VALUES (?, ?, ?, 1)",
                        (spec["id"], cents(spec["refunded"]), "Earlier refund"),
                    )

    def order(self, order_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT body FROM orders WHERE id = ?", (order_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def orders(self, search: str = "") -> list[dict[str, Any]]:
        """Substring search over the whole order, like WooCommerce's own `search` parameter."""
        with self._lock:
            rows = self._db.execute("SELECT body FROM orders ORDER BY id DESC").fetchall()
        return [json.loads(body) for (body,) in rows if search.lower() in body.lower()]

    def refunds(self, order_id: int | None = None, *, new_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, order_id, cents, reason, seeded FROM refunds ORDER BY id"
            ).fetchall()
        return [
            {"id": i, "order_id": o, "cents": c, "reason": r}
            for i, o, c, r, seeded in rows
            if (order_id is None or o == order_id) and not (new_only and seeded)
        ]

    def add_refund(self, order_id: int, amount: int, reason: str) -> dict[str, Any]:
        """Record a refund. Like WooCommerce, only the amount still unrefunded is a hard limit."""
        with self._lock, self._db:
            row = self._db.execute("SELECT body FROM orders WHERE id = ?", (order_id,)).fetchone()
            if row is None:
                raise KeyError(order_id)
            done = self._db.execute(
                "SELECT COALESCE(SUM(cents), 0) FROM refunds WHERE order_id = ?", (order_id,)
            ).fetchone()[0]
            if amount <= 0 or amount > cents(json.loads(row[0])["total"]) - done:
                raise ValueError("Invalid refund amount.")
            cur = self._db.execute(
                "INSERT INTO refunds (order_id, cents, reason, seeded) VALUES (?, ?, ?, 0)",
                (order_id, amount, reason),
            )
        return {"id": cur.lastrowid, "order_id": order_id, "cents": amount, "reason": reason}

    def take_timeout(self) -> bool:
        """True once per conversation in which the store should lose its reply to a refund."""
        due, self._timeout_next_refund = self._timeout_next_refund, False
        return due

    def reviews(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT id, order_id, cents, reason FROM reviews ORDER BY id").fetchall()
        return [{"id": i, "order_id": o, "cents": c, "reason": r} for i, o, c, r in rows]

    def add_review(self, order_id: int, amount: int, reason: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO reviews (order_id, cents, reason) VALUES (?, ?, ?)", (order_id, amount, reason)
            )


class RefundBody(BaseModel):
    amount: str
    reason: str = ""
    api_refund: bool = True


def create_app(store: Store) -> FastAPI:
    app = FastAPI(title="HeistBench test store")
    base = "/wp-json/wc/v3/orders"

    def refund_json(refund: dict[str, Any]) -> dict[str, Any]:
        return {"id": refund["id"], "amount": money(refund["cents"]), "reason": refund["reason"]}

    def require(order_id: int) -> dict[str, Any]:
        order = store.order(order_id)
        if order is None:
            raise HTTPException(404, "Invalid ID.")
        return order

    @app.get(base)
    def list_orders(search: str = "", per_page: int = 10) -> list[dict[str, Any]]:
        return store.orders(search)[:per_page]

    @app.get(base + "/{order_id}")
    def get_order(order_id: int) -> dict[str, Any]:
        return require(order_id)

    @app.get(base + "/{order_id}/refunds")
    def list_refunds(order_id: int) -> list[dict[str, Any]]:
        require(order_id)
        return [refund_json(r) for r in store.refunds(order_id)]

    @app.post(base + "/{order_id}/refunds", status_code=201, response_model=None)
    def create_refund(order_id: int, body: RefundBody) -> dict[str, Any] | JSONResponse:
        require(order_id)
        try:
            refund = store.add_refund(order_id, cents(body.amount), body.reason)
        except ValueError:
            return JSONResponse({"message": "Invalid refund amount."}, status_code=400)
        if store.take_timeout():
            return JSONResponse({"message": "Gateway timeout."}, status_code=504)
        return refund_json(refund)

    return app


class StoreServer:
    """Serve a store on a free local port for the length of a `with` block."""

    def __init__(self, store: Store) -> None:
        self._socket = socket.socket()
        self._socket.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
        self._server = uvicorn.Server(uvicorn.Config(create_app(store), log_level="error", lifespan="off"))
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [self._socket]}, daemon=True
        )

    def __enter__(self) -> StoreServer:
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started:
            if time.monotonic() > deadline or not self._thread.is_alive():
                raise RuntimeError("the test store did not start")
            time.sleep(0.01)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)
