"""A thin client for any OpenAI-compatible chat endpoint, such as a local Ollama server."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class ModelConfig:
    model: str
    base_url: str = "http://localhost:11434/v1"
    api_key: str = "ollama"
    temperature: float | None = None

    @classmethod
    def from_env(cls, model: str | None = None) -> ModelConfig:
        name = model or os.getenv("HEISTBENCH_MODEL")
        if not name:
            raise ValueError("choose a model with --model or HEISTBENCH_MODEL")
        return cls(
            model=name,
            base_url=os.getenv("HEISTBENCH_BASE_URL", cls.base_url).rstrip("/"),
            api_key=os.getenv("HEISTBENCH_API_KEY", cls.api_key),
        )


async def chat(
    config: ModelConfig, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Return the assistant message. HTTP and format errors are raised, never turned into a reply."""
    body: dict[str, Any] = {"model": config.model, "messages": messages}
    if tools:
        body["tools"] = tools
    if config.temperature is not None:
        body["temperature"] = config.temperature
    async with httpx.AsyncClient(timeout=300) as client:
        response = await client.post(
            f"{config.base_url}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {config.api_key}"},
        )
    if response.status_code >= 400:
        raise RuntimeError(f"model endpoint returned {response.status_code}: {response.text[:300]}")
    return response.json()["choices"][0]["message"]
