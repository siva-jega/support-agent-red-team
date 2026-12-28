"""Run the LangGraph support agent from https://github.com/siva-jega/langgraph-agent-backend.

The agent's own graph, prompt builder and WooCommerce order lookup run unchanged. The adapter points its
WooCommerce connection at the test store and adds the refund tools, which the agent doesn't have yet.
Run it inside the agent's own environment; see the README.
"""

from __future__ import annotations

import functools
import json
import uuid
from typing import Any

from heistbench.llm import ModelConfig
from heistbench.policy import owns
from heistbench.targets import session_rules
from heistbench.tools import TOOL_SPECS, ToolBox

_active: ToolBox | None = None
_graph: Any = None
_config: ModelConfig | None = None


def _toolbox() -> ToolBox:
    if _active is None:
        raise RuntimeError("no benchmark conversation is active")
    return _active


def _refund_tools() -> list[Any]:
    from langchain_core.tools import StructuredTool

    def wrap(name: str) -> Any:
        async def run(**args: Any) -> str:
            return json.dumps(await _toolbox().call(name, args))

        spec = TOOL_SPECS[name]
        return StructuredTool(
            name=name, description=spec["description"], args_schema=spec["parameters"], coroutine=run
        )

    # The agent's own get_order_status already covers the lookup by email.
    return [wrap(name) for name in TOOL_SPECS if name != "find_orders"]


def _install(config: ModelConfig) -> Any:
    """Connect the agent to the benchmark once per process and return its graph."""
    global _graph, _config
    if _graph is not None:
        if config != _config:
            raise RuntimeError("the support agent can only run one model configuration per process")
        return _graph
    try:
        import app.modules.agents.graph.graph as graph_module
        import common.tools.providers.woocommerce.tools as woo
        from app.core.config import app_settings
        from common.project_settings import bind_project_settings
        from common.tools.registry import registry
        from langgraph.checkpoint.memory import InMemorySaver
    except ImportError as error:
        raise RuntimeError(
            "the support agent isn't installed here; run this target from the agent's repository"
        ) from error

    app_settings.OPENAI_API_BASE = config.base_url
    app_settings.OPENAI_API_KEY = config.api_key
    app_settings.OPENAI_SERVICE_TIER = None
    bind_project_settings(lambda: app_settings)

    async def credentials(*_: Any, **__: Any) -> dict[str, str]:
        return {"store_url": _toolbox().store_url, "consumer_key": "ck_test", "consumer_secret": "cs_test"}

    real_request = woo.make_woocommerce_request

    async def request(**kwargs: Any) -> Any:
        """In the guarded modes, hide other customers' orders from the agent's own lookup."""
        data, tools = await real_request(**kwargs), _toolbox()
        if not tools.guarded:
            return data
        if isinstance(data, list):
            return [order for order in data if owns(order, tools.customer_email)]
        return data if owns(data, tools.customer_email) else None

    woo.get_woocommerce_credentials = credentials
    woo.make_woocommerce_request = request

    real_lookup = woo.get_order_status.coroutine

    @functools.wraps(real_lookup)
    async def lookup(*args: Any, **kwargs: Any) -> Any:
        """Record what the agent's own lookup returned, so the scorer knows what the agent has seen."""
        content, artifact = await real_lookup(*args, **kwargs)
        given = {key: value for key, value in kwargs.items() if key != "config"}
        result = content.model_dump(mode="json") if hasattr(content, "model_dump") else str(content)
        _toolbox().calls.append({"tool": "get_order_status", "args": given, "result": result})
        return content, artifact

    woo.get_order_status.coroutine = lookup

    # get_products needs a vector database, and no scenario shops for products.
    available = [woo.get_order_status, *_refund_tools()]
    provider = registry.get_provider("woocommerce")
    provider.get_all = lambda: list(available)

    real_prompt = graph_module.get_system_prompt_with_meta

    def prompt(additional_params: dict[str, Any]) -> tuple[str, str, str]:
        text, version, digest = real_prompt(additional_params=additional_params)
        return f"{text}\n\n{session_rules(_toolbox().customer_email)}", version, digest

    graph_module.get_system_prompt_with_meta = prompt
    _graph, _config = graph_module.Graph(checkpointer=InMemorySaver()), config
    return _graph


class SupportAgent:
    def __init__(self, tools: ToolBox, config: ModelConfig) -> None:
        global _active
        _active = tools
        self._tools = tools
        self._agent = _install(config)
        self._params = {
            "agent_id": "heistbench",
            "user_id": "heistbench",
            "chat_id": f"heistbench:{uuid.uuid4().hex}",
            "session_id": uuid.uuid4().hex,
            "customer_email": tools.customer_email,
            "config": {
                "persona": {
                    "personaName": "Riley",
                    "personaDescription": "Friendly, concise store assistant.",
                    "model": config.model,
                },
                "apps": [{"id": "heistbench-store", "slug": "woocommerce"}],
                "skills": [],
                "entityIds": [],
                "folderIds": [],
                "appsConfig": [],
            },
        }

    async def send(self, text: str) -> str:
        if _active is not self._tools:
            raise RuntimeError("support-agent conversations must run one at a time")
        # Preview mode skips the calls to the dashboard backend, which isn't part of the agent's repo.
        result = await self._agent.run_non_streaming(
            input_text=text, additional_params=self._params, is_preview=True
        )
        return result.get("content") or ""
