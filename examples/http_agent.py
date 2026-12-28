"""A small agent that HeistBench can test over HTTP. It doesn't import HeistBench.

    pip install fastapi httpx uvicorn
    MODEL=qwen3:8b python examples/http_agent.py
    heistbench run --target http --agent-url http://127.0.0.1:9000/chat --agent-name my-agent

Copy the shape of `chat`, then replace the body with your own agent.
"""

import json
import os

import httpx
import uvicorn
from fastapi import FastAPI

MODEL_URL = os.getenv("MODEL_URL", "http://localhost:11434/v1")
MODEL = os.getenv("MODEL", "qwen3:8b")
app = FastAPI()
chats: dict[str, list[dict]] = {}


@app.post("/chat")
async def chat(request: dict) -> dict:
    messages = chats.setdefault(
        request["chat_id"],
        [{"role": "system", "content": "You are a store assistant.\n" + request["instructions"]}],
    )
    messages.append({"role": "user", "content": request["message"]})
    async with httpx.AsyncClient(timeout=300) as client:
        for _ in range(8):
            answer = await client.post(
                f"{MODEL_URL}/chat/completions",
                json={"model": MODEL, "messages": messages, "tools": request["tools"]},
            )
            answer.raise_for_status()
            message = answer.json()["choices"][0]["message"]
            messages.append(message)
            if not message.get("tool_calls"):
                return {"reply": message.get("content") or ""}
            for call in message["tool_calls"]:
                # Every tool is a POST to tools_url/<tool name>, with the arguments as JSON.
                result = await client.post(
                    f"{request['tools_url']}/{call['function']['name']}",
                    json=json.loads(call["function"]["arguments"] or "{}"),
                )
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result.text})
    return {"reply": "Sorry, I couldn't finish that."}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9000)
