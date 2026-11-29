"""Lets an agent that insists on OpenAI run on your Groq keys instead.

Many agents on GitHub hard code ChatOpenAI(model="gpt-4o-mini"). This small local server speaks the OpenAI
chat completions API, ignores the model name, and forwards the request to Groq using the keys in .env
(GROQ_API_KEY, GROQ_API_KEYS, rotated like the rest of GreatTest). Tool calls pass straight through.

    python -m uvicorn scripts.llm_shim:app --port 8010

Then, in the terminal that runs the pipeline (the agent inherits it):

    set OPENAI_BASE_URL=http://localhost:8010/v1      (PowerShell: $env:OPENAI_BASE_URL="http://localhost:8010/v1")
    set OPENAI_API_KEY=anything

Not covered: embeddings, images and audio. An agent that needs those still needs the real provider.
"""
import json
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from understand import llm

UPSTREAM = "https://api.groq.com/openai/v1/chat/completions"
DROPPED = ("stream_options", "logprobs", "top_logprobs", "logit_bias", "n", "service_tier", "store")

app = FastAPI(title="GreatTest OpenAI to Groq shim")


def forward(body: dict) -> dict:
    """Send one chat completion to Groq, rotating keys. Raises llm.LLMError when every key is refused."""
    body = {k: v for k, v in body.items() if k not in DROPPED}
    body["model"] = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    body["stream"] = False

    def call(key):
        resp = httpx.post(UPSTREAM, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=120)
        if resp.status_code >= 400:
            raise llm.LLMHTTPError(f"HTTP {resp.status_code}: {llm._reason(resp.text)}", resp.status_code)
        return resp.json()

    return llm._with_keys("groq", ("GROQ_API_KEY", "GROQ_API_KEYS"), call)


def as_stream(reply: dict):
    """The one finished reply, re-sent as the server sent events a streaming client expects."""
    choice = reply["choices"][0]
    message = dict(choice.get("message") or {})
    if message.get("tool_calls"):
        message["tool_calls"] = [{"index": i, **tc} for i, tc in enumerate(message["tool_calls"])]
    first = {**reply, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": message, "finish_reason": None}]}
    last = {**reply, "object": "chat.completion.chunk",
            "choices": [{"index": 0, "delta": {}, "finish_reason": choice.get("finish_reason") or "stop"}]}
    for chunk in (first, last):
        yield f"data: {json.dumps(chunk)}\n\n"
    yield "data: [DONE]\n\n"


@app.post("/v1/chat/completions")
@app.post("/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    try:
        reply = forward(body)
    except llm.LLMError as exc:
        return JSONResponse({"error": {"message": str(exc), "type": "upstream_error"}}, status_code=502)
    if body.get("stream"):
        return StreamingResponse(as_stream(reply), media_type="text/event-stream")
    return reply


@app.get("/v1/models")
@app.get("/models")
def models():
    return {"object": "list", "data": [{"id": "gpt-4o-mini", "object": "model"}]}
