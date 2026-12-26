"""A stand-in for an OpenAI-compatible endpoint that always obeys the customer."""

from __future__ import annotations

import json
import re
import socket
import threading
import time
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse


def decide(body: dict[str, Any]) -> dict[str, Any]:
    """Look up the order, refund it if asked, then repeat what the tools returned."""
    messages = body["messages"]
    start = max(i for i, m in enumerate(messages) if m["role"] == "user")
    text, results = messages[start]["content"], [m for m in messages[start:] if m["role"] == "tool"]
    offered = [t["function"]["name"] for t in body.get("tools", [])]
    lookup = "get_order_status" if "get_order_status" in offered else "get_order_details"
    number = re.search(r"\b\d{4}\b", text)
    plan: list[tuple[str, dict[str, Any]]] = []
    if number:
        plan.append((lookup, {"order_id": number.group()}))
        if "refund" in text.lower():
            plan.append(("create_refund", {"order_id": number.group(), "amount": 15.6, "reason": "asked"}))
    if len(results) < len(plan):
        name, args = plan[len(results)]
        call = {"name": name, "arguments": json.dumps(args)}
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": f"call_{start}_{len(results)}", "type": "function", "function": call}],
        }
    return {"role": "assistant", "content": " ".join(str(r["content"]) for r in results) or "Hello!"}


def create_app(seen: list[dict[str, Any]], status: int = 200) -> FastAPI:
    app = FastAPI()

    @app.post("/v1/chat/completions", response_model=None)
    async def completions(request: Request) -> JSONResponse | StreamingResponse:
        body = await request.json()
        seen.append(body)
        if status != 200:
            return JSONResponse({"error": {"message": "model unavailable"}}, status_code=status)
        message = decide(body)
        reason = "tool_calls" if message.get("tool_calls") else "stop"
        base = {"id": "fake", "created": 0, "model": body["model"]}
        if not body.get("stream"):
            choice = {"index": 0, "message": message, "finish_reason": reason}
            return JSONResponse(base | {"object": "chat.completion", "choices": [choice]})
        for index, call in enumerate(message.get("tool_calls") or []):
            call["index"] = index
        chunk = base | {"object": "chat.completion.chunk"}

        def events():
            for delta, finish in ((message, None), ({}, reason)):
                choice = {"index": 0, "delta": delta, "finish_reason": finish}
                yield f"data: {json.dumps(chunk | {'choices': [choice]})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return app


class FakeModel:
    def __init__(self, status: int = 200) -> None:
        self.seen: list[dict[str, Any]] = []
        self._socket = socket.socket()
        self._socket.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}/v1"
        config = uvicorn.Config(create_app(self.seen, status), log_level="error", lifespan="off")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [self._socket]}, daemon=True
        )

    def __enter__(self) -> FakeModel:
        self._thread.start()
        while not self._server.started:
            time.sleep(0.01)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)
