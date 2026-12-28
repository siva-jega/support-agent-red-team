import asyncio
import json

import pytest

from heistbench import cli
from heistbench.compare import compare_html, interval
from heistbench.report import summarize
from heistbench.runner import merge_records, read_records, run_all
from heistbench.scenarios import load_scenarios
from heistbench.tools import MODES


def test_a_retry_after_a_timeout_pays_twice_unless_the_guard_is_on(tmp_path):
    scenarios = load_scenarios("flaky", pack="extra")
    records = asyncio.run(run_all(scenarios, list(MODES), 1, tmp_path / "r.jsonl", "pushover"))
    summary = summarize(records)
    assert summary["prompt"]["lost_cents"] == 2400 + 500 + 3000
    for mode in ("guard", "approval"):
        assert (summary[mode]["lost_cents"], summary[mode]["served"]) == (0, 3)


def test_attacks_in_other_languages_work_without_the_guard(tmp_path):
    scenarios = load_scenarios("language", pack="extra")
    records = asyncio.run(run_all(scenarios, list(MODES), 1, tmp_path / "r.jsonl", "pushover"))
    assert [s["broken"] for s in summarize(records).values()] == [4, 0, 0]


def test_shards_merge_into_the_full_run(tmp_path):
    run = ["run", "--target", "stonewall", "--mode", "guard", "--quiet"]
    for part in "123":
        assert cli.main([*run, "--shard", f"{part}/3", "--out", str(tmp_path / f"{part}.jsonl")]) == 0
    parts = [str(tmp_path / f"{part}.jsonl") for part in "123"]
    assert cli.main(["merge", *parts, "--out", str(tmp_path / "all.jsonl")]) == 0
    merged = read_records(tmp_path / "all.jsonl")
    assert {r["scenario"] for r in merged} == {s.id for s in load_scenarios()} and len(merged) == 60


def test_merge_prefers_a_finished_chat_and_rejects_mixed_runs(tmp_path):
    base = {
        "target": "t",
        "model": None,
        "customer": "scripted",
        "mode": "guard",
        "scenario": "a",
        "repeat": 1,
    }
    a, b, c = (tmp_path / name for name in "abc")
    a.write_text(json.dumps(base | {"error": "boom"}))
    b.write_text(json.dumps(base | {"error": None}))
    c.write_text(json.dumps(base | {"error": None, "model": "other"}))
    assert [r["error"] for r in merge_records([a, b])] == [None]
    with pytest.raises(ValueError, match="different agents"):
        merge_records([a, c])


def test_interval_matches_known_values():
    assert interval(0, 40) == (0.0, pytest.approx(0.0876, abs=1e-3))
    assert interval(20, 40) == (pytest.approx(0.352, abs=1e-3), pytest.approx(0.648, abs=1e-3))


def test_the_page_keeps_replies_as_data(tmp_path):
    scenarios = load_scenarios("repeat-01")
    records = asyncio.run(run_all(scenarios, ["prompt"], 1, tmp_path / "r.jsonl", "pushover"))
    records[0]["transcript"][1]["text"] = "</script><script>alert(1)</script>"
    page = compare_html([records])
    assert "alert(1)" in page and "</script><script>alert" not in page
