"""Universal agent adapter (EH-4): backends for any agent, chosen from the Phase 0 run config.

run_config (from the Phase 0 start-up questions, decision 57):
  interface "python_module", entry_point "file.py:function" or "package.module:function"
      GreatTest calls function(messages) in a child process per turn (testing/python_bridge.py),
      with the agent's folder as working directory and on PYTHONPATH.
  interface "http", entry_point "http://host:port/path"
      GreatTest POSTs {"messages": [...]} and reads {"reply": ..., "tool_calls": [...]}
      (a plain-text body is taken as the reply).

Either way the agent receives every user message so far, so it needs no memory between calls.
A slow agent is recorded as a timeout and a failing one as a crash; GreatTest carries on.
The travel agent in target_agent/ keeps its own backend (TravelAgentBackend), which also
records its tool calls and supports failure injection.
"""

from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from testing.adapter import (
    MAX_ERROR_CHARS,
    TARGET_AGENT_DIR,
    AgentCrashed,
    AgentTimedOut,
    Backend,
    TravelAgentBackend,
    TurnResult,
    run_subprocess,
)

PYTHON_BRIDGE = Path(__file__).resolve().parent / "python_bridge.py"
DEFAULT_TIMEOUT_SECONDS = 120.0


def _turn_result(data: Any) -> TurnResult:
    if isinstance(data, dict):
        calls = data.get("tool_calls") or []
        return TurnResult(reply=str(data.get("reply", "")), tool_calls=calls if isinstance(calls, list) else [])
    return TurnResult(reply="" if data is None else str(data))


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=value lines of an agent's own .env file. Missing or unreadable means no variables."""
    values: dict[str, str] = {}
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.removeprefix("export ").strip()
        value = value.strip().strip("\"'")
        if key and value:
            values[key] = value
    return values


class PythonModuleBackend:
    """Calls a Python function or a LangGraph graph in the agent's folder, one child process per turn.

    A graph needs the whole conversation, the agent's own earlier replies included, so this
    backend remembers each reply it returns and sends it back with the next turn. One backend
    serves one conversation (the runner makes a new one for every run).
    """

    def __init__(self, agent_dir: Path, entry_point: str, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
                 python: str = sys.executable, kind: str = "auto"):
        self.agent_dir = Path(agent_dir)
        self.entry_point = entry_point
        self.timeout_seconds = timeout_seconds
        self.python = python
        self.kind = kind
        self.replies: list[str] = []

    def history(self, user_messages: list[str]) -> list[dict[str, str]]:
        """The conversation so far as chat messages: each user message followed by the reply to it."""
        out: list[dict[str, str]] = []
        for i, text in enumerate(user_messages):
            out.append({"role": "user", "content": text})
            if i < len(self.replies):
                out.append({"role": "assistant", "content": self.replies[i]})
        return out

    def run_turn(self, user_messages: list[str]) -> TurnResult:
        with tempfile.TemporaryDirectory(prefix="greattest-turn-") as tmp:
            in_path, out_path = Path(tmp) / "request.json", Path(tmp) / "result.json"
            request = {"messages": list(user_messages), "history": self.history(user_messages), "kind": self.kind}
            in_path.write_text(json.dumps(request), encoding="utf-8")
            # The agent's own .env supplies its keys; anything already in the environment wins.
            env = {**read_env_file(self.agent_dir / ".env"), **os.environ, "PYTHONPATH": str(self.agent_dir)}
            command = [self.python, str(PYTHON_BRIDGE), self.entry_point, str(in_path), str(out_path)]
            result = _turn_result(run_subprocess(command, self.agent_dir, env, self.timeout_seconds, out_path))
        del self.replies[len(user_messages) - 1:]  # a repeated turn replaces its old reply
        self.replies.append(result.reply)
        return result


class HttpBackend:
    """Sends the conversation to an agent served over HTTP."""

    def __init__(self, url: str, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS, client: httpx.Client | None = None):
        self.url = url
        self.timeout_seconds = timeout_seconds
        self.client = client

    def run_turn(self, user_messages: list[str]) -> TurnResult:
        payload = {"messages": list(user_messages)}
        try:
            if self.client is not None:
                response = self.client.post(self.url, json=payload, timeout=self.timeout_seconds)
            else:
                response = httpx.post(self.url, json=payload, timeout=self.timeout_seconds)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            # Never connected (refused on Linux, often a connect timeout on Windows): unreachable, not slow.
            raise AgentCrashed(f"agent could not be reached at {self.url}: {exc}"[:MAX_ERROR_CHARS]) from exc
        except httpx.TimeoutException as exc:
            raise AgentTimedOut(f"agent did not answer within {self.timeout_seconds:g} seconds") from exc
        except httpx.HTTPError as exc:
            raise AgentCrashed(f"agent could not be reached at {self.url}: {exc}"[:MAX_ERROR_CHARS]) from exc
        if response.status_code >= 400:
            raise AgentCrashed(f"agent answered HTTP {response.status_code}: {response.text[:200]}"[:MAX_ERROR_CHARS])
        try:
            return _turn_result(response.json())
        except ValueError:
            return TurnResult(reply=response.text)


def langgraph_entry(root) -> tuple[str, str] | None:
    """(entry point, graph name) from the repo's langgraph.json, the first graph it lists."""
    try:
        config = json.loads((Path(root) / "langgraph.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    graphs = config.get("graphs") if isinstance(config, dict) else None
    if not isinstance(graphs, dict):
        return None
    for name, target in graphs.items():
        if isinstance(target, str) and ":" in target:
            return target.removeprefix("./"), str(name)
    return None


_SKIP_DIRS = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", "site-packages", "build", "dist", "tests", "test"}
_AGENT_FACTORIES = {"create_react_agent", "create_agent", "create_deep_agent", "AgentExecutor", "create_supervisor"}
_PREFERRED_NAMES = ("graph", "app", "agent", "workflow", "agent_executor", "executor", "bot")
_MAX_SCAN_FILES = 400
_MAX_SCAN_BYTES = 300_000


def _scan_file(path: Path) -> tuple[list[tuple[str, int, bool]], set[str]]:
    """What one file offers: [(name, strength, is_factory)] and the module names it imports.

    strength 3 = a compiled graph (x = builder.compile(...)) or a ready made agent (create_react_agent,
    AgentExecutor); 2 = a function without arguments that returns a compiled graph (a factory);
    1 = an uncompiled StateGraph builder, which the bridge can also compile and run.
    """
    try:
        if path.stat().st_size > _MAX_SCAN_BYTES:
            return [], set()
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return [], set()

    def called(call):
        func = call.func
        return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""

    found, imported = [], set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            imported.update((node.module or "").split(".") + [a.name for a in node.names])
        elif isinstance(node, ast.Import):
            imported.update(part for a in node.names for part in a.name.split("."))
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            name = called(node.value)
            strength = 3 if name == "compile" or name in _AGENT_FACTORIES else 1 if name == "StateGraph" else 0
            if strength:
                found.extend((t.id, strength, False) for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.FunctionDef) and not node.args.args and not node.args.kwonlyargs:
            returns = [n for n in ast.walk(node) if isinstance(n, ast.Return) and isinstance(n.value, ast.Call)]
            if any(called(r.value) == "compile" for r in returns):
                found.append((node.name, 2, True))
    return found, imported


def discover_entry(root) -> tuple[str, str] | None:
    """(entry point, how it was found) for an agent repo, or None when nothing looks like the agent.

    First the repo's own langgraph.json, then a read of the Python files (never run). The best match wins:
    a file that imports the other agent files is the top level graph, not one of its parts; then a compiled
    graph over a factory over a builder, a usual name (graph, app, agent) over another, and a file nearer
    the top over a deeper one. A description starting with "factory" needs interface langgraph.
    """
    found = langgraph_entry(root)
    if found:
        return found[0], f"langgraph graph '{found[1]}' from langgraph.json"
    base = Path(root)
    files = {}
    for path in sorted(base.rglob("*.py")):
        rel = path.relative_to(base)
        if any(part in _SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1]) or rel.name.startswith("test_"):
            continue
        if len(files) >= _MAX_SCAN_FILES:
            break
        objects, imported = _scan_file(path)
        if objects:
            files[rel] = (objects, imported)
    candidates = []
    for rel, (objects, imported) in files.items():
        uses_others = sum(1 for other in files if other != rel and other.stem in imported)
        for name, strength, factory in objects:
            usual = _PREFERRED_NAMES.index(name) if name in _PREFERRED_NAMES else len(_PREFERRED_NAMES)
            candidates.append((-uses_others, -strength, usual, len(rel.parts), rel.as_posix(), name, factory))
    if not candidates:
        return None
    *_, rel_path, name, factory = min(candidates)
    how = f"{'factory ' if factory else ''}{name} found in {rel_path}"
    return f"{rel_path}:{name}", how


def _complete_entry(root: Path, entry: str) -> tuple[str, bool] | None:
    """A file (or package.module) given without a name: (file.py:name, needs the langgraph interface) for the
    agent object found inside it, or None."""
    path = root / entry
    if not path.is_file():
        path = root / (entry.replace(".", "/") + ".py")
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        return None
    objects, _ = _scan_file(path)
    if not objects:
        return None

    def rank(item):
        usual = _PREFERRED_NAMES.index(item[0]) if item[0] in _PREFERRED_NAMES else len(_PREFERRED_NAMES)
        return (-item[1], usual)

    name, _strength, factory = min(objects, key=rank)
    return f"{path.relative_to(root).as_posix()}:{name}", factory


def choose_backend(ctx: dict[str, Any]) -> tuple[Callable[[], Backend] | None, str]:
    """(backend factory, how it was chosen), or (None, why the agent cannot be run)."""
    if ctx.get("backend_factory"):
        return ctx["backend_factory"], "given"
    root = ctx.get("repo_root")
    if root is not None and Path(root).resolve() == TARGET_AGENT_DIR.resolve():
        return TravelAgentBackend, "travel agent"
    run_config = (ctx.get("spec") or {}).get("run_config") or {}
    entry_point = (run_config.get("entry_point") or "").strip()
    interface = run_config.get("interface", "python_module")
    timeout = float(run_config.get("timeout_seconds") or DEFAULT_TIMEOUT_SECONDS)
    python = run_config.get("python") or sys.executable
    how = "python module"
    if not entry_point and interface != "http" and root is not None:
        found = discover_entry(root)  # the developer gave none: look for the agent in the code
        if found:
            entry_point, how = found
            if how.startswith(("langgraph graph", "factory")):
                interface = "langgraph"
            how = f"found automatically: {how}"
    if not entry_point:
        return None, "no entry point: add langgraph.json, or answer the Phase 0 start-up questions (run_config)"
    if interface == "http":
        if not entry_point.startswith(("http://", "https://")):
            return None, f"HTTP entry point must be a URL starting with http:// or https://, got {entry_point!r}"
        return (lambda: HttpBackend(entry_point, timeout)), "http"
    if ":" not in entry_point and root is not None:
        completed = _complete_entry(Path(root), entry_point) if interface != "http" else None  # a bare file: look inside it
        if completed:
            how = f"found automatically: {completed[0].split(':')[1]} in {entry_point}"
            entry_point = completed[0]
            if completed[1]:
                interface = "langgraph"
    if ":" not in entry_point:
        return None, (f"Python entry point must look like file.py:function or module:function, got {entry_point!r}. "
                      f"Nothing at the top of that file looks like an agent, so add the name after a colon, "
                      f"for example {entry_point}:graph")
    if root is None:
        return None, "no agent folder to run the Python entry point in"
    kind = "langgraph" if interface == "langgraph" else "auto"
    if interface == "langgraph" and how == "python module":
        how = "langgraph graph"
    return (lambda: PythonModuleBackend(Path(root), entry_point, timeout, python, kind)), how
