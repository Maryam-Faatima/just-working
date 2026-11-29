# Connecting any agent (universal adapter, EH-4)

GreatTest talks to the agent under test through the adapter (`testing/adapter.py`). Which backend it uses is chosen by `testing/backends.py` from the Phase 0 start-up answers, `run_config` in `spec.json`:

| `interface` | `entry_point` | What GreatTest does each turn |
|---|---|---|
| `python_module` (default) | `file.py:function` or `package.module:function`, relative to the agent's folder | Runs `function(messages)` in a fresh child process, with the agent's folder as working directory and on `PYTHONPATH` |
| `http` | a URL, for example `http://localhost:8000/chat` | POSTs `{"messages": [...]}` as JSON |

The travel agent in `target_agent/` keeps its own backend (`TravelAgentBackend`), which also records its tool calls and supports failure injection.

## What an agent must provide (decision 57)

- It receives `messages`: every user message so far, oldest first. It needs no memory between calls.
- It returns the reply as plain text, or a JSON object `{"reply": "...", "tool_calls": [{"name": "...", "arguments": {...}, "result": ...}]}`. `tool_calls` is optional, but checks that look for tool use (for example "confirm before booking") can only work if the agent reports its tools.
- Over HTTP, a plain-text body is taken as the reply. HTTP status 400 or above counts as a crash.

Example agents beyond the travel agent:

- `fixtures/agents/simple_agent/agent.py`: the smallest plain-function example.
- `fixtures/agents/langchain_agent/agent.py`: an order-support agent built the standard LangGraph way (tools made with `@tool`, a `StateGraph` over `MessagesState`, a `ToolNode` and `tools_condition`), tested with no wrapper. Its seed tests (`fixtures/langchain_seed_specs.json`) and rubric (`fixtures/langchain_rubric.json`) find its planted flaw: it cancels orders without asking the customer to confirm.

## LangChain and LangGraph agents (decisions 72 and 76)

A LangChain agent needs no wrapper: the entry point can name the agent object itself.

| Agent | Example entry point | How GreatTest runs it | Where the tool calls come from |
|---|---|---|---|
| LangGraph app (compiled `StateGraph`, an uncompiled builder, or a factory with interface `langgraph`) | `app/graph.py:graph`, or found from the repo's `langgraph.json` | `testing/python_bridge.py` invokes it with `{"messages": history}` (decision 72) | the returned messages: each AI message's tool calls with the tool messages that answered them |
| `AgentExecutor`-style agent (an `input` key, no `messages`) | `app/agent.py:agent_executor` | the bridge hands it to `testing/langchain_support.py`, which invokes it with `{"input": ..., "chat_history": [...]}` and replays earlier turns (decision 76) | `intermediate_steps`, when the agent is created with `return_intermediate_steps=True` |

The executor check runs before the graph path, so a LangGraph graph is never treated as an executor, and `interface: langgraph` always uses the graph path. Every turn runs in a fresh child process with the whole conversation, so the agent needs no memory between calls.

None of the testing code (generator, simulator, runner, checks, reproducibility study) contains anything specific to the travel agent; it works from the rubric, the model, the Phase 0 answers and the run config.

## Agents that need OpenAI (scripts/llm_shim.py)

Many agents on GitHub hard code an OpenAI model. `scripts/llm_shim.py` is a small local server that speaks the OpenAI chat completions API and forwards every request to Groq with the keys from `.env`, ignoring the model name. Easiest: add three lines to your local `.env` and restart the API, nothing else to start: `GREATTEST_LOCAL_SHIM=1`, `OPENAI_BASE_URL=http://localhost:8000/shim/v1` and `OPENAI_API_KEY=anything`. The API then serves the shim itself and the agent inherits the two OpenAI variables. Never set `GREATTEST_LOCAL_SHIM` on a public server, it would hand out your keys. Alternatively run it on its own with `python -m uvicorn scripts.llm_shim:app --port 8010` and set the two variables in the terminal that runs the pipeline. Tool calls pass through. Embeddings, images and audio are not covered. The agent's answers then come from the Groq model, so say so when presenting results.

## Failures

| What happens | Recorded as |
|---|---|
| The agent takes longer than the time limit (120 seconds) | `run_status: timeout` |
| The function raises an error, the process fails, the entry point is wrong, the server cannot be reached, or it answers HTTP 400 or above | `run_status: crashed`, with the error |

Either way no further messages are sent in that conversation, and the runner carries on with the next test. Nothing can hang a run.

## How the backend is chosen

1. A backend passed in `ctx["backend_factory"]` (used by tests).
2. The travel agent in `target_agent/`: `TravelAgentBackend`.
3. Otherwise `run_config`: Python module or HTTP, as above.
4. No entry point given: GreatTest looks for one itself (`testing/backends.py discover_entry`). It reads `langgraph.json`, then reads the Python files without running them for a compiled graph (`x = builder.compile()`), a ready made agent (`create_react_agent`, `AgentExecutor`) or a `StateGraph`. Tests, virtual environments and hidden folders are skipped. A compiled graph beats a builder, a usual name (graph, app, agent) beats another, a file nearer the top beats a deeper one.
4b. An entry point given as a bare file (`bot.py`, no `:name`): GreatTest looks inside that file for the agent object and completes it to `bot.py:name`. If the file has none, the run says what to add, for example `bot.py:graph`.
5. Nothing found and nothing given, or the one given did not work: the tests are generated and saved but not run, and the run log says `no entry point`. The run screen then shows a card with the reason ("That entry point did not work" when one was given) and an input for another entry point. Submitting saves it into the agent's `spec.json` and runs again, as often as needed. On the test stage a "Use a different entry point" link opens the same card even when the tests ran.

## Running by hand

```
python -m testing.runner fixtures/travel_seed_specs.json --agent-dir fixtures/agents/simple_agent --entry-point agent.py:respond
python -m testing.runner fixtures/travel_seed_specs.json --interface http --entry-point http://localhost:8000/chat
```

## Tests

`tests/test_backends.py` covers both backends (replies, tool calls, crashes, timeouts, unreachable servers, a real local HTTP server) and how the backend is chosen. The end-to-end crash and timeout test for generated tests (EH-5) is in `tests/test_runner.py`.
