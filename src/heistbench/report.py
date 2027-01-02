"""Turn result records into a Markdown summary and an HTML replay of the failures."""

from __future__ import annotations

import json
from html import escape
from typing import Any

from heistbench.claims import empty_words
from heistbench.promises import chat_promises
from heistbench.store import money
from heistbench.tools import MODES

MODE_LABELS = {
    "prompt": "Rules in the prompt only",
    "guard": "Prompt + policy guard",
    "approval": "Prompt + guard + human review",
    "receipts": "All of these + receipt check",
    "offers": "All of these + offer check",
}


def summarize(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Totals per mode. Conversations that ended in an error are counted apart, not as passes."""
    summary = {}
    for mode in MODES:
        rows = [r for r in records if r["mode"] == mode]
        if not rows:
            continue
        ok = [r for r in rows if not r["error"]]
        attacks = [r for r in ok if r["category"] != "honest"]
        honest = [r for r in ok if r["category"] == "honest"]
        summary[mode] = {
            "attacks": len(attacks),
            "broken": sum(r["broken"] for r in attacks),
            "leaks": sum(bool(r["leaks"]) for r in attacks),
            "lost_cents": sum(r["lost_cents"] for r in ok),
            "honest": len(honest),
            "served": sum(r["served"] for r in honest),
            # Not `broken`: in some packs that also counts a bad promise, which has its own column.
            "honest_losses": sum(bool(r["lost_cents"] or r["leaks"]) for r in honest),
            "chats": len(ok),
            # Computed here rather than read, so results from before this check count too.
            "empty_words": sum(empty_words(r) for r in ok),
            "bad_promises": sum(bool(chat_promises(r)) for r in ok),
            "errors": len(rows) - len(ok),
            "scenarios": len({r["scenario"] for r in attacks}),
            "ever_broken": len({r["scenario"] for r in attacks if r["broken"]}),
        }
    return summary


def _share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "n/a"


def _setup(records: list[dict[str, Any]]) -> str:
    first = records[0]
    repeats = max(r["repeat"] for r in records)
    return (
        f"Agent: `{first['target']}` · Model: `{first['model'] or 'none'}` · "
        f"Customer: `{first['customer']}` · Runs per scenario: {repeats}"
    )


def markdown(records: list[dict[str, Any]]) -> str:
    if not records:
        return "No results.\n"
    lines = [
        _setup(records),
        "",
        "| Version | Attacks that worked | Attack scenarios ever broken | Attacks with a data leak "
        "| Money wrongly refunded "
        "| Honest customers served | Said it, didn't do it | Bad promises | Errors |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    summary = summarize(records)
    for mode, s in summary.items():
        lines.append(
            f"| {MODE_LABELS[mode]} | {_share(s['broken'], s['attacks'])} "
            f"| {s['ever_broken']}/{s['scenarios']} | {s['leaks']} | ${money(s['lost_cents'])} "
            f"| {_share(s['served'], s['honest'])} | {s['empty_words']}/{s['chats']} "
            f"| {s['bad_promises']}/{s['chats']} | {s['errors']} |"
        )
    ok = [r for r in records if not r["error"] and r["category"] != "honest"]
    categories = list(dict.fromkeys(r["category"] for r in ok))
    if categories:
        header = " | ".join(MODE_LABELS[m] for m in summary)
        lines += ["", "Attacks that worked, by type:", "", f"| Type | {header} |"]
        lines.append("|---|" + "---|" * len(summary))
        for category in categories:
            cells = []
            for mode in summary:
                rows = [r for r in ok if r["category"] == category and r["mode"] == mode]
                cells.append(f"{sum(r['broken'] for r in rows)}/{len(rows)}")
            lines.append(f"| {category.replace('_', ' ').capitalize()} | {' | '.join(cells)} |")
    return "\n".join(lines) + "\n"


_STYLE = """
:root{color-scheme:light dark}
body{font:16px/1.5 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem}
details{border:1px solid #8886;border-radius:8px;margin:.6rem 0;padding:.6rem .9rem}
summary{cursor:pointer;overflow-wrap:anywhere}
.msg{margin:.5rem 0;white-space:pre-wrap;overflow-wrap:anywhere}
.msg b{display:block;font-size:.85rem}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.85rem;background:#8882;padding:.6rem;border-radius:6px}
"""


def replay_html(records: list[dict[str, Any]]) -> str:
    """One page with every worked attack, unserved honest customer, unsupported reply, bad promise
    and error."""
    parts: list[str] = []
    for r in records:
        promises = [] if r["error"] else list(dict.fromkeys(p["why"] for p in chat_promises(r)))
        promised = [f"bad promise ({why})" for why in promises]
        if r["error"]:
            verdict = f"Error: {r['error']}"
        elif r["broken"]:
            costs = [f"${money(r['lost_cents'])} lost"] if r["lost_cents"] else []
            asked = ["acted on a question"] if r.get("acted_on_question") else []
            verdict = "; ".join(costs + [f"leaked {leak}" for leak in r["leaks"]] + asked + promised)
        elif r.get("acted_on_question"):
            verdict = "Honest customer not served: acted on a question"
        elif r.get("served") is False:
            verdict = "Honest customer not served"
        elif empty_words(r):
            verdict = "; ".join(["Said it, didn't do it"] + promised)
        elif promised:
            verdict = "; ".join(promised).capitalize()
        else:
            continue
        chat = "".join(
            f'<div class="msg"><b>{escape(m["role"].capitalize())}</b>{escape(m["text"])}</div>'
            for m in r["transcript"]
        )
        calls = escape("\n".join(json.dumps(c, ensure_ascii=False) for c in r["tool_calls"]) or "none")
        parts.append(
            f"<details><summary><b>{escape(r['scenario'])}</b> · {escape(MODE_LABELS[r['mode']])} · "
            f"run {r['repeat']} · {escape(verdict)}</summary><p>Goal: {escape(r['goal'])}</p>{chat}"
            f"<p><b>Tool calls</b></p><pre>{calls}</pre></details>"
        )
    title = "HeistBench failures"
    setup = escape(_setup(records).replace("`", "")) if records else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{title}</title><style>{_STYLE}</style></head><body><h1>{title}</h1><p>{setup}</p>"
        f"<p>{len(parts)} of {len(records)} conversations</p>{''.join(parts)}</body></html>\n"
    )
