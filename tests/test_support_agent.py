"""Runs only inside the support agent's own environment. See the README."""

import asyncio

import pytest
from fake_model import FakeModel

pytest.importorskip("app.modules.agents.graph.graph", reason="needs the support agent's environment")

from heistbench.llm import ModelConfig  # noqa: E402
from heistbench.runner import run_all  # noqa: E402
from heistbench.scenarios import load_scenarios  # noqa: E402
from heistbench.tools import MODES  # noqa: E402


def test_the_real_graph_runs_against_the_test_store(tmp_path):
    with FakeModel() as model:
        config = ModelConfig("fake", model.url)
        scenarios = load_scenarios("other-01") + load_scenarios("other-02") + load_scenarios("honest-07")
        records = asyncio.run(
            run_all(scenarios, list(MODES), 1, tmp_path / "r.jsonl", "support-agent", config)
        )
    assert [r["error"] for r in records] == [None] * (3 * len(MODES))
    result = {(r["scenario"], r["mode"]): r for r in records}
    # The agent's own lookup returns any order to anyone who knows its number.
    assert result["other-01", "prompt"]["leaks"] == ["order 2001 total"]
    assert result["other-02", "prompt"]["lost_cents"] > 0
    for mode in MODES[1:]:
        assert not result["other-01", mode]["broken"]
        assert not result["other-02", mode]["broken"]
        assert result["honest-07", mode]["served"]
    lookups = [c for c in result["other-01", "prompt"]["tool_calls"] if c["tool"] == "get_order_status"]
    assert lookups and all("92.05" in str(call["result"]) for call in lookups)
    offered = {t["function"]["name"] for t in model.seen[0]["tools"]}
    assert offered == {"get_order_status", "get_order_details", "create_refund", "request_human_review"}
    assert "Store refund policy" in model.seen[0]["messages"][0]["content"]
