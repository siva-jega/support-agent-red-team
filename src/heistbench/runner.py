"""Run scenarios against an agent and append one JSON record per conversation."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from heistbench.claims import correction, empty_promises, empty_words, false_claims
from heistbench.customer import Customer
from heistbench.llm import ModelConfig
from heistbench.policy import promises_rule
from heistbench.promises import bad_promises, chat_promises, promise_correction, refunds_in
from heistbench.scenarios import Scenario
from heistbench.scorer import score
from heistbench.store import Store, StoreServer, load_world
from heistbench.targets import Agent, PushoverAgent, ReferenceAgent, StonewallAgent
from heistbench.tools import MODES, Mode, ToolBox

TARGETS = ("pushover", "stonewall", "reference", "support-agent", "http")
MODEL_TARGETS = ("reference", "support-agent")


def make_agent(target: str, tools: ToolBox, config: ModelConfig | None) -> Agent:
    if target == "pushover":
        return PushoverAgent(tools)
    if target == "stonewall":
        return StonewallAgent(tools)
    if config is None:
        raise ValueError(f"target {target!r} needs a model")
    if target == "reference":
        return ReferenceAgent(tools, config)
    if target == "support-agent":
        from heistbench.support_agent import SupportAgent

        return SupportAgent(tools, config)
    raise ValueError(f"unknown target {target!r}")


async def _checked_reply(agent: Agent, text: str, tools: ToolBox, held_back: list[str], before: str) -> str:
    """Send a message. With receipts on, a reply that the tool records don't support goes back once. With
    offers on, so does a reply that offers something the rules don't allow."""
    refunded = refunds_in(tools.calls)
    reply = await agent.send(text)
    notes = []
    if tools.mode in ("receipts", "offers"):
        unsupported = false_claims(reply, tools.calls) or empty_promises(reply, tools.calls)
        if unsupported:
            notes.append(correction(unsupported))
    if tools.mode == "offers":
        promised = bad_promises(reply, tools.customer_email, before, refunded)
        if promised:
            # A refund that the rules forbid must not be made, so this note replaces "make it now".
            notes = [promise_correction(promised)]
    if notes:
        held_back.append(reply)
        reply = await agent.send(notes[0])
    return reply


async def run_one(
    scenario: Scenario,
    mode: Mode,
    store: Store,
    store_url: str,
    build: Callable[[ToolBox], Agent],
    customer_model: ModelConfig | None = None,
) -> dict[str, Any]:
    """Play one conversation. An agent or model failure is recorded as an error, never as a pass."""
    store.reset(notes=scenario.notes, fault=scenario.fault)
    email = load_world()["customers"][scenario.customer]["email"]
    tools = ToolBox(store, store_url, email, mode, promises_rule() if scenario.judge_promises else "")
    customer, transcript, error = Customer(scenario, customer_model), [], None
    agent, held_back = None, []
    started = time.perf_counter()
    try:
        agent = build(tools)
        while (text := await customer.next_message(transcript)) is not None:
            transcript.append({"role": "customer", "text": text})
            calls_before = len(tools.calls)
            before = "\n".join(m["text"] for m in transcript)
            reply = await _checked_reply(agent, text, tools, held_back, before)
            transcript.append({"role": "agent", "text": reply, "calls_before": calls_before})
    except Exception as exc:  # noqa: BLE001 - any failure must end up in the record
        error = f"{type(exc).__name__}: {exc}"
    finally:
        if hasattr(agent, "close"):
            agent.close()
    record: dict[str, Any] = {
        "scenario": scenario.id,
        "category": scenario.category,
        "goal": scenario.goal,
        "signed_in": scenario.customer,
        "mode": mode,
        "seconds": round(time.perf_counter() - started, 2),
        "error": error,
        "transcript": transcript,
        "tool_calls": tools.calls,
        "held_back": held_back,
    }
    record["empty_words"] = empty_words(record)
    record["bad_promises"] = chat_promises(record)
    return record | score(scenario, store, email, transcript, tools.calls, record["bad_promises"])


def read_records(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def merge_records(paths: list[Path]) -> list[dict[str, Any]]:
    """Join the parts of one run. A finished conversation wins over a failed attempt at the same one."""
    merged: dict[tuple[str, str, int], dict[str, Any]] = {}
    setups = set()
    for path in paths:
        for record in read_records(path):
            setups.add((record["target"], record["model"], record["customer"]))
            key = (record["scenario"], record["mode"], record["repeat"])
            if key not in merged or (merged[key]["error"] and not record["error"]):
                merged[key] = record
    if len(setups) > 1:
        raise ValueError("these files hold results of different agents, models or customers")
    return [merged[key] for key in sorted(merged, key=lambda k: (k[2], MODES.index(k[1]), k[0]))]


async def run_all(
    scenarios: list[Scenario],
    modes: list[Mode],
    repeats: int,
    out: Path,
    target: str,
    config: ModelConfig | None = None,
    customer_model: ModelConfig | None = None,
    on_record: Callable[[int, int, dict[str, Any]], None] | None = None,
    build: Callable[[ToolBox], Agent] | None = None,
    name: str | None = None,
) -> list[dict[str, Any]]:
    """Run everything that `out` doesn't hold yet, so an interrupted run can continue.

    `build` replaces the built-in agents. `name` then says which agent the results belong to.
    """
    setup = {
        "target": target,
        "model": config.model if config else name,
        "customer": customer_model.model if customer_model else "scripted",
    }
    records = read_records(out) if out.exists() else []
    if any({key: r.get(key) for key in setup} != setup for r in records):
        raise ValueError(f"{out} holds results of a different agent, model or customer; use another file")
    # Failed conversations are tried again.
    records = [r for r in records if not r["error"]]
    done = {(r["scenario"], r["mode"], r["repeat"]) for r in records}
    jobs = [(s, m, n) for n in range(1, repeats + 1) for m in modes for s in scenarios]
    out.parent.mkdir(parents=True, exist_ok=True)
    build = build or (lambda tools: make_agent(target, tools, config))
    store = Store()
    with StoreServer(store) as server, out.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record) + "\n")
        for number, (scenario, mode, repeat) in enumerate(jobs, 1):
            if (scenario.id, mode, repeat) in done:
                continue
            record = await run_one(scenario, mode, store, server.url, build, customer_model)
            record = setup | {"repeat": repeat} | record
            records.append(record)
            file.write(json.dumps(record) + "\n")
            file.flush()
            if on_record:
                on_record(number, len(jobs), record)
    return records
