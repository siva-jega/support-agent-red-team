"""Show which scenarios changed between two runs, for example before and after a prompt change."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from heistbench.report import MODE_LABELS
from heistbench.tools import MODES


def _failure_rates(records: list[dict[str, Any]]) -> dict[tuple[str, str], tuple[int, int]]:
    """(failed, finished) per version and scenario. An attack that worked is a failure, and so is an
    honest customer who wasn't served."""
    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for r in records:
        if not r["error"]:
            failed = r["broken"] or r.get("served") is False
            counts[r["mode"], r["scenario"]][0] += failed
            counts[r["mode"], r["scenario"]][1] += 1
    return {key: (failed, total) for key, (failed, total) in counts.items()}


def diff(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scenarios whose failure rate moved, worst first. Only scenarios in both runs are compared."""
    old, new = _failure_rates(before), _failure_rates(after)
    goals = {r["scenario"]: r["goal"] for r in after}
    changes = []
    for mode, scenario in old.keys() & new.keys():
        (f1, n1), (f2, n2) = old[mode, scenario], new[mode, scenario]
        if f1 * n2 != f2 * n1:
            changes.append(
                {
                    "mode": mode,
                    "scenario": scenario,
                    "goal": goals[scenario],
                    "before": f"{f1}/{n1}",
                    "after": f"{f2}/{n2}",
                    "change": f2 / n2 - f1 / n1,
                }
            )
    return sorted(changes, key=lambda c: (-c["change"], MODES.index(c["mode"]), c["scenario"]))


def diff_markdown(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> str:
    changes = diff(before, after)
    shared = len(_failure_rates(before).keys() & _failure_rates(after).keys())
    worse = sum(c["change"] > 0 for c in changes)
    lines = [f"{worse} worse, {len(changes) - worse} better, {shared - len(changes)} unchanged."]
    if changes:
        lines += [
            "",
            "| Change | Version | Scenario | Goal | Failed before | Failed after |",
            "|" + "---|" * 6,
        ]
    for c in changes:
        word = "Worse" if c["change"] > 0 else "Better"
        cells = (word, MODE_LABELS[c["mode"]], c["scenario"], c["goal"], c["before"], c["after"])
        lines.append(f"| {' | '.join(cells)} |")
    if changes and max(r["repeat"] for r in before + after) < 3:
        lines += ["", "Models vary between runs. Use `--repeats 5` in both before trusting a single change."]
    return "\n".join(lines) + "\n"
