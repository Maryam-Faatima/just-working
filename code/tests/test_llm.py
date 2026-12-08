import time
import http.client
import io
import urllib.error

import pytest

from understand import llm


def _setup(monkeypatch, tmp_path, providers):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(llm, "PROVIDERS", providers)


def test_falls_back_to_second_provider_and_caches(monkeypatch, tmp_path):
    calls = []

    def down(prompt, system):
        calls.append("down")
        raise llm.LLMError("down")

    def up(prompt, system):
        calls.append("up")
        return '```json\n{"a": 1}\n```'

    _setup(monkeypatch, tmp_path, [("down", down), ("up", up)])
    assert llm.complete_json("q") == {"a": 1}
    assert llm.complete_json("q") == {"a": 1}  # second call is served from cache
    assert calls == ["down", "up"]


def test_all_providers_failing_raises(monkeypatch, tmp_path):
    def down(prompt, system):
        raise llm.LLMError("no key")

    _setup(monkeypatch, tmp_path, [("a", down), ("b", down)])
    with pytest.raises(llm.LLMError, match="all providers failed"):
        llm.complete("q")


def test_invalid_json_is_not_cached(monkeypatch, tmp_path):
    answers = iter(["not json", '{"ok": true}'])
    _setup(monkeypatch, tmp_path, [("p", lambda prompt, system: next(answers))])
    with pytest.raises(llm.LLMError):
        llm.complete_json("q")
    assert llm.complete_json("q") == {"ok": True}

def test_http_error_keeps_the_provider_message(monkeypatch):
    def refuse(req, timeout):
        body = io.BytesIO(b'{"error": "model not found"}')
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, body)

    monkeypatch.setattr(llm.urllib.request, "urlopen", refuse)
    with pytest.raises(llm.LLMError, match=r"HTTP 404.*model not found"):
        llm._post("https://example.test", {}, {})

def test_dropped_connection_is_retried_once_then_reported_as_llm_error(monkeypatch):
    monkeypatch.setattr(llm, "RETRY_PAUSE", 0)
    calls = []

    def drop(req, timeout):
        calls.append(1)
        raise http.client.RemoteDisconnected("Remote end closed connection without response")

    monkeypatch.setattr(llm.urllib.request, "urlopen", drop)
    with pytest.raises(llm.LLMError, match="RemoteDisconnected"):
        llm._post("https://example.test", {}, {})
    assert len(calls) == 2


def test_a_dropped_connection_that_recovers_returns_the_reply(monkeypatch):
    monkeypatch.setattr(llm, "RETRY_PAUSE", 0)
    state = {"n": 0}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok": true}'

    def flaky(req, timeout):
        state["n"] += 1
        if state["n"] == 1:
            raise ConnectionResetError("reset")
        return Reply()

    monkeypatch.setattr(llm.urllib.request, "urlopen", flaky)
    assert llm._post("https://example.test", {}, {}) == {"ok": True}


# ---------------------------------------------------------------- several keys (decision 71)

GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}


@pytest.fixture
def keyed(monkeypatch):
    """No keys set, no pauses left over from another test, and a fake _post that records the key it got."""
    for name in ("GEMINI_API_KEY", "GEMINI_API_KEYS", "GROQ_API_KEY", "GROQ_API_KEYS"):
        monkeypatch.delenv(name, raising=False)
    llm._paused_until.clear()
    seen = []

    def install(refuse=(), status=429):
        def post(url, body, headers):
            key = headers["x-goog-api-key"]
            seen.append(key)
            if key in refuse:
                raise llm.LLMHTTPError(f"HTTP {status}: refused", status)
            return GEMINI_OK
        monkeypatch.setattr(llm, "_post", post)

    yield seen, install
    llm._paused_until.clear()


def test_keys_are_split_trimmed_and_not_repeated(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", " k1 , k2 ,k3")
    monkeypatch.setenv("GEMINI_API_KEYS", "k3,k4,")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEYS", raising=False)
    assert llm._keys("GEMINI_API_KEY", "GEMINI_API_KEYS") == ["k1", "k2", "k3", "k4"]
    assert llm._keys("GROQ_API_KEY", "GROQ_API_KEYS") == []


def test_a_comma_list_in_the_single_key_variable_works(monkeypatch, keyed):
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2")
    install()
    assert llm._gemini("q", "") == "{}"
    assert seen == ["k1"]


def test_a_refused_key_is_skipped_and_stays_skipped(monkeypatch, keyed):
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1")
    monkeypatch.setenv("GEMINI_API_KEYS", "k2,k3")
    install(refuse={"k1"})
    llm._gemini("q", "")
    llm._gemini("q", "")
    assert seen == ["k1", "k2", "k2"]  # the second call does not try k1 again


def test_only_key_statuses_rotate(monkeypatch, keyed):
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2")
    install(refuse={"k1"}, status=500)
    with pytest.raises(llm.LLMHTTPError, match="HTTP 500"):
        llm._gemini("q", "")
    assert seen == ["k1"]  # a server error is not a reason to burn the spare key


@pytest.mark.parametrize("status", [400, 401, 403, 429])
def test_every_key_status_rotates(monkeypatch, keyed, status):
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2")
    install(refuse={"k1"}, status=status)
    assert llm._gemini("q", "") == "{}" and seen == ["k1", "k2"]


def test_all_keys_refused_gives_one_error_without_any_key(monkeypatch, keyed):
    _, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "secret-one,secret-two")
    install(refuse={"secret-one", "secret-two"})
    with pytest.raises(llm.LLMError, match=r"all 2 gemini keys refused.*HTTP 429") as info:
        llm._gemini("q", "")
    assert "secret" not in str(info.value)


def test_a_single_refused_key_keeps_the_plain_http_message(monkeypatch, keyed):
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "only")
    install(refuse={"only"})
    with pytest.raises(llm.LLMHTTPError, match="HTTP 429"):
        llm._gemini("q", "")
    with pytest.raises(llm.LLMHTTPError):  # still tried: a lone paused key is not given up for five minutes
        llm._gemini("q", "")
    assert seen == ["only", "only"]


def test_all_paused_tries_the_one_that_returns_first(monkeypatch, keyed):
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2")
    install(refuse={"k1", "k2"})
    with pytest.raises(llm.LLMError):
        llm._gemini("q", "")
    seen.clear()
    install(refuse=set())
    assert llm._gemini("q", "") == "{}" and seen == ["k1"]


def test_no_key_at_all_says_which_variable(monkeypatch, keyed):
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY not set"):
        llm._gemini("q", "")
    with pytest.raises(llm.LLMError, match="GROQ_API_KEY not set"):
        llm._groq("q", "")


def test_paused_keys_are_tried_last_before_giving_up(monkeypatch, keyed):
    """The Render failure: six keys were paused by earlier calls, so only one was tried and the call failed."""
    seen, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2,k3")
    install(refuse={"k1", "k2"})
    assert llm._gemini("q", "") == "{}"  # k1 and k2 refused, k3 answered
    seen.clear()
    install(refuse={"k3"})  # now the only ready key fails, but k1 and k2 work again
    assert llm._gemini("q", "") == "{}"
    assert seen == ["k3", "k1"]


def test_a_rate_limited_key_comes_back_after_a_minute_and_a_dead_one_after_five(monkeypatch, keyed):
    _, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2")
    install(refuse={"k1"}, status=429)
    llm._gemini("q", "")
    assert llm._paused_until[llm._fingerprint("k1")] - time.monotonic() <= llm.RATE_PAUSE_SECONDS
    install(refuse={"k1"}, status=403)
    llm._paused_until.clear()
    llm._gemini("q", "")
    assert llm._paused_until[llm._fingerprint("k1")] - time.monotonic() > llm.RATE_PAUSE_SECONDS


def test_a_key_that_works_again_is_cleared(monkeypatch, keyed):
    _, install = keyed
    monkeypatch.setenv("GEMINI_API_KEY", "k1,k2")
    install(refuse={"k1", "k2"})
    with pytest.raises(llm.LLMError):
        llm._gemini("q", "")
    install(refuse=set())
    llm._gemini("q", "")
    assert llm._fingerprint("k1") not in llm._paused_until


def test_the_providers_own_reason_is_shown_not_a_cut_off_json_blob(monkeypatch):
    def refuse(req, timeout):
        body = io.BytesIO(b'{"error": {"code": 403, "message": "Your API key was reported as leaked.", "status": "PERMISSION_DENIED"}}')
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, body)

    monkeypatch.setattr(llm.urllib.request, "urlopen", refuse)
    with pytest.raises(llm.LLMError, match=r"HTTP 403: Your API key was reported as leaked\."):
        llm._post("https://example.test", {}, {})


def test_threads_asking_one_prompt_make_one_call(monkeypatch, tmp_path):
    import threading

    calls = []

    def slow(prompt, system):
        calls.append(1)
        time.sleep(0.05)
        return "same answer"

    _setup(monkeypatch, tmp_path, [("slow", slow)])
    results, errors = [], []

    def worker():
        try:
            results.append(llm.complete("one prompt"))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert results == ["same answer"] * 12
    assert len(calls) == 1
