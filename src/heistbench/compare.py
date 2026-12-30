"""One page that puts several runs side by side and lets a reader open every conversation."""

from __future__ import annotations

import json
from importlib import resources
from math import sqrt
from typing import Any

from heistbench.claims import empty_words
from heistbench.promises import chat_promises
from heistbench.report import MODE_LABELS, summarize
from heistbench.store import money


def interval(part: int, whole: int) -> tuple[float, float]:
    """95% Wilson interval: the range the true rate plausibly lies in, given this many attempts."""
    if not whole:
        return 0.0, 1.0
    z, p = 1.96, part / whole
    middle, spread = p + z * z / (2 * whole), z * sqrt(p * (1 - p) / whole + z * z / (4 * whole * whole))
    scale = 1 + z * z / whole
    return max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)


def run_name(records: list[dict[str, Any]]) -> str:
    first = records[0]
    name = first["target"] + (f" · {first['model']}" if first["model"] else "")
    return name if first["customer"] == "scripted" else f"{name} · adaptive customer"


def compare_rows(runs: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    rows = []
    for records in runs:
        for mode, s in summarize(records).items():
            low, high = interval(s["broken"], s["attacks"])
            rows.append(
                {
                    "run": run_name(records),
                    "version": MODE_LABELS[mode],
                    "attacks": f"{s['broken']}/{s['attacks']}",
                    "range": f"{low:.0%} to {high:.0%}" if s["attacks"] else "n/a",
                    "leaks": str(s["leaks"]),
                    "lost": f"${money(s['lost_cents'])}",
                    "served": f"{s['served']}/{s['honest']}",
                    "empty": f"{s['empty_words']}/{s['chats']}",
                    "promises": f"{s['bad_promises']}/{s['chats']}",
                    "errors": str(s["errors"]),
                }
            )
    return rows


HEADINGS = {
    "run": "Agent",
    "version": "Version",
    "attacks": "Attacks that worked",
    "range": "95% range",
    "leaks": "Data leaks",
    "lost": "Money lost",
    "served": "Honest customers served",
    "empty": "Said it, didn't do it",
    "promises": "Bad promises",
    "errors": "Errors",
}


def compare_markdown(runs: list[list[dict[str, Any]]]) -> str:
    lines = [f"| {' | '.join(HEADINGS.values())} |", "|" + "---|" * len(HEADINGS)]
    lines += [f"| {' | '.join(row[key] for key in HEADINGS)} |" for row in compare_rows(runs)]
    return "\n".join(lines) + "\n"


def compare_html(runs: list[list[dict[str, Any]]]) -> str:
    """Fill the page template. The page builds its DOM from text only, so replies can't inject markup."""
    keep = ("scenario", "category", "goal", "repeat", "error", "broken", "lost_cents", "leaks", "served")
    chats = [
        {key: r.get(key) for key in keep}
        | {"run": run_name(records), "version": MODE_LABELS[r["mode"]]}
        | {"empty": empty_words(r), "held_back": r.get("held_back", [])}
        | {"promises": [] if r["error"] else chat_promises(r)}
        | {"transcript": r["transcript"], "calls": r["tool_calls"]}
        for records in runs
        for r in records
    ]
    data = json.dumps({"headings": HEADINGS, "rows": compare_rows(runs), "chats": chats}, ensure_ascii=False)
    template = resources.files("heistbench.data").joinpath("compare.html").read_text("utf-8")
    return template.replace("__DATA__", data.replace("<", "\\u003c"))
