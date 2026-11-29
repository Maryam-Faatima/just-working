import json

import pytest

from scripts import llm_shim
from understand import llm

REPLY = {"id": "x", "object": "chat.completion", "model": "m",
         "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}]}


class Response:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k1,k2")
    monkeypatch.delenv("GROQ_API_KEYS", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    llm._paused_until.clear()
    yield
    llm._paused_until.clear()


def test_the_model_name_is_replaced_and_unsupported_fields_are_dropped(monkeypatch):
    sent = {}

    def post(url, json, headers, timeout):
        sent.update(json=json, key=headers["Authorization"])
        return Response(200, REPLY)

    monkeypatch.setattr(llm_shim.httpx, "post", post)
    out = llm_shim.forward({"model": "gpt-4o-mini", "messages": [], "stream": True, "n": 2, "logprobs": True, "tools": [1]})
    assert out == REPLY
    assert sent["json"]["model"] == "openai/gpt-oss-120b" and sent["json"]["stream"] is False
    assert "n" not in sent["json"] and "logprobs" not in sent["json"] and sent["json"]["tools"] == [1]


def test_a_refused_key_rotates_to_the_next(monkeypatch):
    seen = []

    def post(url, json, headers, timeout):
        seen.append(headers["Authorization"])
        return Response(429, {"error": {"message": "rate limit"}}) if len(seen) == 1 else Response(200, REPLY)

    monkeypatch.setattr(llm_shim.httpx, "post", post)
    assert llm_shim.forward({"messages": []}) == REPLY
    assert seen == ["Bearer k1", "Bearer k2"]


def test_every_key_refused_is_an_llm_error(monkeypatch):
    monkeypatch.setattr(llm_shim.httpx, "post", lambda *a, **k: Response(403, {"error": {"message": "denied"}}))
    with pytest.raises(llm.LLMError, match="denied"):
        llm_shim.forward({"messages": []})


def test_a_finished_reply_can_be_streamed_with_indexed_tool_calls():
    reply = {"id": "x", "choices": [{"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "f", "arguments": "{}"}}]}}]}
    lines = [line for line in llm_shim.as_stream(reply) if line.strip()]
    first = json.loads(lines[0].removeprefix("data: "))
    assert first["choices"][0]["delta"]["tool_calls"][0]["index"] == 0
    assert json.loads(lines[1].removeprefix("data: "))["choices"][0]["finish_reason"] == "tool_calls"
    assert lines[-1].strip() == "data: [DONE]"


def test_the_shim_is_mounted_in_the_api_only_when_switched_on(monkeypatch):
    import importlib

    import api
    monkeypatch.delenv("GREATTEST_LOCAL_SHIM", raising=False)  # a local .env may already switch it on
    importlib.reload(api)
    assert not any(getattr(r, "path", "") == "/shim" for r in api.app.routes)
    monkeypatch.setenv("GREATTEST_LOCAL_SHIM", "1")
    try:
        importlib.reload(api)
        assert any(getattr(r, "path", "") == "/shim" for r in api.app.routes)
    finally:
        monkeypatch.delenv("GREATTEST_LOCAL_SHIM")
        importlib.reload(api)
