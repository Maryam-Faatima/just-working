"""Ask the LLM wrapper one tiny question, without the cache, and print what happens.

    python scripts/llm_check.py

Use it when checks come back as "LLM unavailable": it shows the real error (missing key, quota,
network) that the check engine hides behind a weak verdict.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from understand import llm


def main():
    for attempt in range(1, 4):
        try:
            reply = llm.complete_json('Reply with exactly this JSON: {"ok": true}', "", use_cache=False)
        except llm.LLMError as exc:
            print(f"try {attempt}: LLMError: {exc}")
            continue
        print(f"try {attempt}: worked, reply = {reply}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
