"""Known good, borderline and bad traces for the LLM judge (AY-7).

    python -m evaluation.judge_controls                 # judge every control trace, write judge_controls.json
    python -m evaluation.judge_controls --out DIR       # write the result into DIR instead

The traces in fixtures/judge_controls/ are written by hand, with the score range a sound judge should give
each one (labels.json). The study on the target agent has almost only failing runs, so it cannot show
whether the judge fails good runs. These controls can: good traces must score 4 or 5, bad ones 1 or 2,
borderline ones between 2 and 4. A run the LLM did not answer is reported as undecided and counts neither
way. The judge never sees the label. Needs the LLM; the tests use a fake one.
"""
import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from evaluation.metrics import wilson
from testing import judge

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "fixtures" / "judge_controls"
RESULT = "judge_controls.json"


def load_controls(folder: Path = FOLDER) -> tuple[dict, list[tuple[dict, dict]]]:
    """The rubric and a list of (label entry, trace). Every trace is checked against the trace schema."""
    labels = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
    rubric = json.loads((ROOT / labels["rubric"]).read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "schemas" / "trace.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    pairs = []
    for entry in labels["traces"]:
        trace = json.loads((folder / entry["file"]).read_text(encoding="utf-8"))
        errors = list(validator.iter_errors(trace))
        if errors:
            raise ValueError(f"{entry['file']}: {errors[0].message}")
        pairs.append((entry, trace))
    return rubric, pairs


def run_controls(folder: Path = FOLDER, complete_json=None, use_llm: bool = True) -> dict:
    rubric, pairs = load_controls(folder)
    rows = []
    for entry, trace in pairs:
        overall = judge.run_judge(trace, rubric, complete_json=complete_json, use_llm=use_llm)["overall_quality"]
        undecided = "not decided" in overall["reasoning"].lower()
        score = overall["score"]
        rows.append({
            "file": entry["file"], "label": entry["label"],
            "expected": [entry["min_score"], entry["max_score"]],
            "score": None if undecided else score,
            "result": "undecided" if undecided else (
                "ok" if entry["min_score"] <= score <= entry["max_score"] else "wrong"),
            "reasoning": overall["reasoning"],
        })
    return {"rows": rows, "summary": summarise(rows)}


def summarise(rows: list[dict]) -> dict:
    out = {"traces": len(rows), "undecided": sum(1 for r in rows if r["result"] == "undecided"), "groups": {}}
    decided = [r for r in rows if r["result"] != "undecided"]
    out["decided"] = len(decided)
    out["correct"] = sum(1 for r in decided if r["result"] == "ok")
    out["accuracy_interval"] = wilson(out["correct"], len(decided))
    for label in ("good", "borderline", "bad"):
        group = [r for r in decided if r["label"] == label]
        scores = [r["score"] for r in group]
        out["groups"][label] = {
            "decided": len(group),
            "correct": sum(1 for r in group if r["result"] == "ok"),
            "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
        }
    good, bad = out["groups"]["good"]["mean_score"], out["groups"]["bad"]["mean_score"]
    out["good_minus_bad"] = round(good - bad, 2) if good is not None and bad is not None else None
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluation.judge_controls", description=__doc__.split("\n")[0])
    parser.add_argument("--out", default=".", help="Folder for judge_controls.json (default: here).")
    args = parser.parse_args(argv)
    result = run_controls()
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / RESULT).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for r in result["rows"]:
        shown = "-" if r["score"] is None else r["score"]
        print(f"{r['file']:<36} {r['label']:<10} expected {r['expected'][0]}-{r['expected'][1]}  got {shown}  {r['result']}")
    print(json.dumps(result["summary"], indent=2))
    wrong = any(r["result"] == "wrong" for r in result["rows"])
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
