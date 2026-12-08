# GreatTest

![CI](https://github.com/Maryam-Faatima/GreatTest/actions/workflows/ci.yml/badge.svg)

Evidence-based adaptive testing framework for conversational AI agents (text primary, voice secondary).
It statically analyzes an agent's repository to build a behavioral model, tests the running agent
with persona-driven dialogue, and reconciles what the code claims against what the agent actually does.

## Status
Early development (FYP-1).

## Structure
| Folder | Purpose |
|--------|---------|
| `schemas/` | JSON schemas for requirements spec, model entry, test spec, trace, finding and rubric |
| `fixtures/` | Sample JSON outputs for others to build and test against |
| `target_agent/` | Sample booking agent used as the test target |
| `understand/` | Phase 1 — parsing, call graph, RAG, model store, reconciliation |
| `testing/` | Phase 2 — adapter, personas, execution, judging |
| `evidence/` | Phase 3 — evidence graph, report, API/CLI |
| `tests/` | Unit tests |
| `docs/` | `decisions.md`, diagrams, action register |

## Documentation
- docs/schemas.md: data contracts between modules and why they are shaped this way
- docs/decisions.md: log of design decisions with reasons

## Setup
Requires Python 3.11 or newer (CI uses 3.12; Python 3.10 fails on import because `datetime.UTC` does not exist there) and git.

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env  (keys are optional)
ruff check .
pytest -q
python -m pipeline <git URL | zip | folder> --no-ask --no-llm
```
Without an LLM key the pipeline still runs and keeps the rule-based model. To also run the tests that start the real target agent, run `pip install -r target_agent/requirements.txt` first.
## Backend Render link
https://greattest.onrender.com

## Frontend Vercel Link
https://great-test.vercel.app/
