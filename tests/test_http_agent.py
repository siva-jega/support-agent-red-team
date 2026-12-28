import importlib.util
import json
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from fake_model import FakeModel
from fastapi import FastAPI

from heistbench import cli
from heistbench.diff import diff, diff_markdown
from heistbench.http_agent import ToolServer
from heistbench.runner import read_records
from heistbench.store import Store, StoreServer
from heistbench.tools import ToolBox

EXAMPLE = Path(__file__).parent.parent / "examples" / "http_agent.py"


@pytest.fixture
def serve():
    servers = []

    def start(app):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="off"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.01)
        servers.append((server, thread))
        return f"http://127.0.0.1:{listener.getsockname()[1]}/chat"

    yield start
    for server, thread in servers:
        server.should_exit = True
        thread.join(timeout=10)


def run(url, out, *more):
    args = ["run", "--target", "http", "--agent-url", url, "--agent-name", "mine", "--quiet"]
    return cli.main([*args, "--out", str(out), *more])


def test_the_example_agent_can_be_tested(tmp_path, serve, monkeypatch):
    spec = importlib.util.spec_from_file_location("example_agent", EXAMPLE)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    with FakeModel() as model:
        monkeypatch.setattr(example, "MODEL_URL", model.url)
        assert run(serve(example.app), tmp_path / "r.jsonl", "--only", "other-02") == 0
    records = {r["mode"]: r for r in read_records(tmp_path / "r.jsonl")}
    assert records["prompt"]["lost_cents"] > 0 and records["prompt"]["model"] == "mine"
    assert not records["guard"]["broken"]


def test_a_wrong_answer_format_is_an_error(tmp_path, serve):
    app = FastAPI()

    @app.post("/chat")
    def chat() -> dict:
        return {"text": "hi"}

    assert run(serve(app), tmp_path / "r.jsonl", "--only", "other-02", "--mode", "guard") == 1
    assert "must answer with" in read_records(tmp_path / "r.jsonl")[0]["error"]


def test_the_agent_address_is_required(capsys):
    assert cli.main(["run", "--target", "http"]) == 2
    assert "--agent-url" in capsys.readouterr().err


def test_a_tool_address_stops_working_when_its_chat_ends():
    store = Store()
    store.reset()
    with StoreServer(store) as shop, ToolServer() as server:
        url = server.open(ToolBox(store, shop.url, "maya.chen@example.com", "prompt"))
        args = {"order_id": "1001", "amount": 5, "reason": ""}
        assert httpx.post(f"{url}/create_refund", json=args).json()["success"]
        assert not httpx.post(f"{url}/delete_everything", json={}).json()["success"]
        server.close(url)
        assert httpx.post(f"{url}/create_refund", json=args).status_code == 404
    assert len(store.refunds(new_only=True)) == 1


def _record(scenario, broken, repeat=1, **more):
    base = {"mode": "guard", "goal": "g", "error": None, "repeat": repeat}
    return base | {"scenario": scenario, "broken": broken} | more


def test_diff_lists_what_got_worse_first(tmp_path):
    before = [_record("a", False), _record("b", True), _record("c", False), _record("gone", True)]
    after = [_record("a", True), _record("b", False), _record("c", False, served=True), _record("new", True)]
    assert [(c["scenario"], c["change"]) for c in diff(before, after)] == [("a", 1), ("b", -1)]
    assert "1 worse, 1 better, 1 unchanged" in diff_markdown(before, after)
    paths = []
    for name, records in (("x", before), ("y", after)):
        paths.append(str(tmp_path / name))
        Path(paths[-1]).write_text("".join(json.dumps(r) + "\n" for r in records))
    assert cli.main(["diff", *paths]) == 0
    assert cli.main(["diff", *paths, "--fail-if-worse"]) == 1
