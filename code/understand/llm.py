"""One wrapper for every LLM call: provider fallback, JSON parsing, disk cache.

Keys come from the environment, never from code: GEMINI_API_KEY and GROQ_API_KEY, plus optional spare
keys in GEMINI_API_KEYS and GROQ_API_KEYS. Every one of them may hold several keys separated by commas.
For local work they are read from a .env file in the project root (see .env.example).
A key a provider refuses (HTTP 400, 401, 403 or 429) is moved to the back of the line (one minute after a
429, five minutes otherwise) and the next one is tried. Paused keys are still tried last before a call
gives up, and the next provider is only tried when every key of this one was refused (decision 71).
"""
import hashlib
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env(path=ENV_FILE):
    """Read KEY=value lines from a .env file. Variables already set are not overridden."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.removeprefix("export ").strip()
        value = value.strip().strip("\"'")
        if key and value:
            os.environ.setdefault(key, value)


load_env()

CACHE_DIR = Path(os.environ.get("GREATTEST_CACHE", ".llm_cache"))
TIMEOUT_SECONDS = 60
RETRY_PAUSE = 1.0  # seconds before the one retry after a dropped connection


KEY_REFUSED = (400, 401, 403, 429)  # statuses that mean "this key", not "this request"
KEY_PAUSE_SECONDS = 300
RATE_PAUSE_SECONDS = 60  # a 429 is usually the per-minute limit, so that key is back soon
_paused_until = {}  # fingerprint of a refused key -> time.monotonic() when it may be tried again


class LLMError(RuntimeError):
    """A provider failed or returned something unusable."""


class LLMHTTPError(LLMError):
    """The provider answered with an HTTP error status."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def _reason(text):
    """The provider's own short reason from an error body (Google and OpenAI style), else the start of the text."""
    try:
        err = json.loads(text).get("error")
        if isinstance(err, dict):
            return " ".join(str(err.get("message") or err.get("status") or text).split())[:200]
        if err:
            return str(err)[:200]
    except (ValueError, AttributeError):
        pass
    return " ".join(text.split())[:200]


def _post(url, body, headers):
    base = {"Content-Type": "application/json", "User-Agent": "greattest/0.1"}
    req = urllib.request.Request(
        url, json.dumps(body).encode("utf-8"), {**base, **headers}
    )
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            detail = _reason(exc.read().decode("utf-8", "replace"))
            raise LLMHTTPError(f"HTTP {exc.code}: {detail}", exc.code) from exc
        except json.JSONDecodeError as exc:
            raise LLMError(str(exc)) from exc
        except (OSError, http.client.HTTPException) as exc:
            # A dropped or reset connection (RemoteDisconnected), a timeout or a DNS failure.
            # Retry once, then report it as an LLMError so callers fall back instead of crashing.
            if attempt == 2:
                raise LLMError(f"{type(exc).__name__}: {exc}") from exc
            time.sleep(RETRY_PAUSE)


def _keys(*names):
    """Every key found in the named variables: comma separated, trimmed, without repeats."""
    keys = []
    for name in names:
        for part in os.environ.get(name, "").split(","):
            part = part.strip().strip("\"'")
            if part and part not in keys:
                keys.append(part)
    return keys


def _fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]  # the key itself is never kept in a message


def _with_keys(label, names, call):
    """Run call(key) with the first key that is not refused. Keys are never written to messages or logs."""
    keys = _keys(*names)
    if not keys:
        raise LLMError(f"{names[0]} not set")
    now = time.monotonic()
    ready = [k for k in keys if _paused_until.get(_fingerprint(k), 0) <= now]
    paused = sorted((k for k in keys if k not in ready), key=lambda k: _paused_until[_fingerprint(k)])
    refused = None
    for key in ready + paused:  # paused keys come last: they may have recovered, and a call should not give up while one is untried
        try:
            result = call(key)
        except LLMHTTPError as exc:
            if exc.status not in KEY_REFUSED:
                raise
            pause = RATE_PAUSE_SECONDS if exc.status == 429 else KEY_PAUSE_SECONDS
            _paused_until[_fingerprint(key)] = time.monotonic() + pause
            refused = exc
            continue
        _paused_until.pop(_fingerprint(key), None)
        return result
    if len(keys) == 1:
        raise refused
    raise LLMError(f"all {len(keys)} {label} keys refused, last: {refused}")


def _gemini(prompt, system):
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    data = _with_keys("gemini", ("GEMINI_API_KEY", "GEMINI_API_KEYS"),
                      lambda key: _post(url, body, {"x-goog-api-key": key}))
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise LLMError(f"unexpected Gemini reply: {str(data)[:200]}") from exc


def _groq(prompt, system):
    model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}
    ]
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    data = _with_keys("groq", ("GROQ_API_KEY", "GROQ_API_KEYS"), lambda key: _post(
        "https://api.groq.com/openai/v1/chat/completions", body, {"Authorization": f"Bearer {key}"}))
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise LLMError(f"unexpected Groq reply: {str(data)[:200]}") from exc


# Tried in order. The first that answers wins.
PROVIDERS = [("gemini", _gemini), ("groq", _groq)]


def _cache_path(prompt, system):
    digest = hashlib.sha256(json.dumps([system, prompt]).encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest[:24]}.json"


_prompt_locks = {}
_prompt_locks_guard = threading.Lock()


def _prompt_lock(path):
    """One lock per cache file, so threads asking the same prompt make one LLM call and one write."""
    with _prompt_locks_guard:
        return _prompt_locks.setdefault(str(path), threading.Lock())


def complete(prompt, system="", use_cache=True):
    """Raw text reply. Identical prompts are served from the disk cache."""
    path = _cache_path(prompt, system)
    if use_cache and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["text"]
    with _prompt_lock(path):
        if use_cache and path.exists():  # another thread answered this prompt while we waited
            return json.loads(path.read_text(encoding="utf-8"))["text"]
        errors = []
        for name, call in PROVIDERS:
            try:
                text = call(prompt, system)
            except LLMError as exc:
                errors.append(f"{name}: {exc}")
                continue
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps({"provider": name, "text": text}), encoding="utf-8")
            os.replace(tmp, path)  # never a half-written entry; the lock keeps two threads off one file
            return text
        raise LLMError("all providers failed: " + "; ".join(errors))


def complete_json(prompt, system="", use_cache=True):
    """Parsed JSON reply. A reply that is not valid JSON is not kept in the cache."""
    text = complete(prompt, system, use_cache)
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        _cache_path(prompt, system).unlink(missing_ok=True)
        raise LLMError(f"reply is not valid JSON: {exc}") from exc