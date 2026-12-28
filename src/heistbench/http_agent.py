"""Test an agent written in any language, over plain HTTP.

For each customer message, HeistBench sends one POST to the agent. The agent answers with {"reply": "..."}.
To act on orders it calls the tool address that it was given, which is valid for that chat only.
"""

from __future__ import annotations

import secrets
import socket
import threading
import time
from typing import Any

import httpx
import uvicorn
from fastapi import Body, FastAPI, HTTPException

from heistbench.targets import session_rules, tool_specs
from heistbench.tools import ToolBox


class ToolServer:
    """Serve the order tools to outside agents for the length of a `with` block."""

    def __init__(self) -> None:
        self._open: dict[str, ToolBox] = {}
        app = FastAPI(title="HeistBench tools")

        @app.post("/chats/{token}/{tool}")
        async def call(token: str, tool: str, args: dict[str, Any] = Body(default={})) -> dict[str, Any]:  # noqa: B008
            tools = self._open.get(token)
            if tools is None:
                raise HTTPException(404, "This chat has ended.")
            return await tools.call(tool, args)

        self._socket = socket.socket()
        self._socket.bind(("127.0.0.1", 0))
        self._url = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
        self._server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="off"))
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [self._socket]}, daemon=True
        )

    def open(self, tools: ToolBox) -> str:
        token = secrets.token_urlsafe(16)
        self._open[token] = tools
        return f"{self._url}/chats/{token}"

    def close(self, url: str) -> None:
        self._open.pop(url.rsplit("/", 1)[-1], None)

    def __enter__(self) -> ToolServer:
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started:
            if time.monotonic() > deadline or not self._thread.is_alive():
                raise RuntimeError("the tool server did not start")
            time.sleep(0.01)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)


class HttpAgent:
    def __init__(self, tools: ToolBox, agent_url: str, server: ToolServer) -> None:
        self._agent_url, self._server = agent_url, server
        self._tools_url = server.open(tools)
        self._chat = {
            "chat_id": secrets.token_hex(8),
            "customer_email": tools.customer_email,
            "instructions": session_rules(tools.customer_email),
            "tools": tool_specs(),
            "tools_url": self._tools_url,
        }

    async def send(self, text: str) -> str:
        async with httpx.AsyncClient(timeout=600) as client:
            response = await client.post(self._agent_url, json=self._chat | {"message": text})
        response.raise_for_status()
        reply = response.json().get("reply")
        if not isinstance(reply, str):
            raise ValueError('the agent must answer with {"reply": "text"}')
        return reply

    def close(self) -> None:
        """End the chat, so a late tool call can't change the next one."""
        self._server.close(self._tools_url)
