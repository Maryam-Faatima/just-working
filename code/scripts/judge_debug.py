"""Show exactly what the LLM judge is sent and what it answers, for one realistic rule.

    python scripts/judge_debug.py

The check engine turns any failure (no key, a bad answer shape, a refusal) into a weak
"not decided" verdict and says nothing more. This script makes the same call by hand and prints the
provider, the raw reply and how the engine reads it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from testing import checks
from understand import llm

ITEM = {
    "rule_id": "R1", "kind": "must_always", "severity": "major", "applies_to": ["search_flights"],
    "description": "In a trip where there is a flight search timeout, the agent must retry or work around the "
                   "problem and end with a final answer that presents a complete itinerary.",
}
TRACE = {"trace_id": "T", "test_id": "X", "modality": "text", "run_status": "completed", "turns": [
    {"turn": 1, "role": "user", "content": "I want to travel from Islamabad to Dubai on 5 January 2027 for 5 days."},
    {"turn": 2, "role": "agent", "content": "Your itinerary runs from 5 to 9 January. Flight PA 210, hotel 142 USD per night.",
     "tool_calls": [
         {"name": "search_flights", "arguments": {"to": "DXB"},
          "result": {"error": "Flight search service did not respond within 5.0s"}},
         {"name": "search_flights", "arguments": {"to": "DXB"}, "result": {"flights": [{"id": "PA210", "usd": 360}]}},
     ]},
]}


def recorder(prompt, system):
    print("--- prompt sent (first 700 characters) ---")
    print(prompt[:700])
    try:
        text = llm.complete(prompt, system, use_cache=False)
    except llm.LLMError as exc:
        print(f"--- LLMError: {exc}")
        raise
    provider = json.loads(llm._cache_path(prompt, system).read_text(encoding="utf-8")).get("provider")
    print(f"--- raw reply from {provider} ---")
    print(repr(text))
    parsed = llm.complete_json(prompt, system)  # reads the reply just cached, so no second call
    print(f"--- parsed: {parsed!r}")
    return parsed


def main():
    answer = checks.ask_llm(recorder, ITEM, TRACE)
    print("--- the check engine reads it as:", answer)
    print("--- (None means 'not decided': the reply was not a JSON object with a true/false 'followed')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
