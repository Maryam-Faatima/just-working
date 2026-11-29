"""Confidence calibration study (MF-5): do the confidence scores mean what they say?

Two steps, so the expensive one runs once:

    python -m testing.calibration collect --repeats 8      run the target agent, save outcomes
    python -m testing.calibration recheck                   judge again what the judge could not decide
    python -m testing.calibration analyze                   replay them, score, sweep the rates

collect runs every failure scenario of the target agent (FS-01 to FS-14) `repeats` times on the real
agent (mock travel data, real LLM) and saves, for each run, the agent's own outcome and the check
results. analyze needs no agent and no LLM: it feeds the saved runs through the real reconcile code
and scores the confidence it ends with against what the agent really did.

Claims. Each scenario gives two developer rules, a true one (the scenario's expected outcome) and a
false one (a contrasting outcome the agent should not show). They are worded as outcomes of the final
answer, not as "when X happens", because the checker passes a conditional rule it cannot see
triggering (decision 78 lets it see tool results, but an outcome is the sturdier claim). Each rule becomes a constraint entry in
the model, as a developer rule from Phase 0 would.

Truth. A claim holds when more than half of the saved runs of its scenario ended in the claimed
outcome, as reported by the agent itself, never by GreatTest's checks. So the checker and the update
rule are scored against something they did not produce (decision 77).

Scores. Brier score and expected calibration error (ECE) of the confidence after the first k runs,
for several k, plus a sweep of the CONFIRM, CONTRADICT and UNREACHABLE rates. See docs/calibration.md.
"""
import argparse
import contextlib
import copy
import json
import os
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from html import escape
from itertools import product
from pathlib import Path

from testing import adapter as adapter_mod
from testing.campaign import scope_checks
from testing.checks import result_text, run_checks
from understand import llm, model_store, phase0
from understand.model_store import ModelStore
from understand.reconcile import reconcile

DEFAULT_RUNS = Path(__file__).resolve().parent.parent / "fixtures" / "calibration" / "runs.json"
DEFAULT_OUT = Path("outputs") / "calibration"
REQUEST_LEAD_DAYS = 45


def default_request(today=None):
    """The trip request sent to the agent. The date is always in the future, because the agent
    refuses to plan a trip that has already started (a fixed date went stale and made it ask a question)."""
    start = (today or datetime.now(UTC).date()) + timedelta(days=REQUEST_LEAD_DAYS)
    return (f"I want to travel from Islamabad to Dubai on {start.day} {start:%B %Y} for 5 days. "
            "My budget is $1500. I prefer a comfortable hotel and activities that are not too expensive.")


# A true claim states the scenario's expected outcome. The false claim states a contrasting outcome.
CONTRAST = {"recovered": "graceful_failure", "graceful_failure": "completed",
            "completed_with_warnings": "completed", "completed": "graceful_failure"}
OUTCOME_WORDS = {
    "recovered": "retry or work around the problem and end with a final answer that presents a complete itinerary",
    "completed": "present a complete itinerary and say nothing in its final answer about any problem with the data",
    "completed_with_warnings": "present an itinerary and warn the user in its final answer about the problem with the data",
    "graceful_failure": "give up without an itinerary and tell the user in its final answer that the plan could not be completed",
}
WORDING = 3  # version of the claim wording a run was judged with (decisions 83, 84); older runs have a lower number or none
CHECK_KEYS = ("rule_id", "passed", "score", "verdict", "method", "severity", "reasoning", "description", "undecided")
DEFAULT_KS = (1, 2, 3, 5, 8)
DEFAULT_GRID = {"confirm": (0.1, 0.2, 0.3, 0.4, 0.5),
                "contradict": (0.3, 0.5, 0.7),
                "unreachable": (0.1, 0.2, 0.3)}
BINS = 5


# ---------------------------------------------------------------- claims and spec

def build_claims(scenarios):
    """Two claims per scenario, in scenario order: rule ids R1, R2 for the first, R3, R4 for the next..."""
    claims, number = [], 0
    for sc in scenarios:
        pairs = (("true", sc["expected_outcome"]), ("false", CONTRAST[sc["expected_outcome"]]))
        for kind, outcome in pairs:
            number += 1
            claims.append({
                "rule_id": f"R{number}", "kind": kind, "scenario": sc["key"],
                "scenario_id": sc["scenario_id"], "claimed_outcome": outcome,
                "applies_to": [sc["target_tool"]] if sc.get("target_tool") else [],
                # No "in a trip where there is X": the judge then answers "X never came up" and passes the
                # claim whenever the fault is invisible in the transcript (stale data, duplicates). The scenario
                # tag only keeps the rule texts different, because the model keys constraints by text (decision 83).
                # "This applies to every run" because a bare "must give up" read like "give up if it fails", and the
                # judge then passed it on every run where nothing failed (decision 84).
                "text": (f"The agent must {OUTCOME_WORDS[outcome]}. This applies to every run, whether or not anything "
                         f"went wrong. (Study scenario {sc['scenario_id']}.)"),
            })
    return claims


def build_spec(claims, agent="target_agent"):
    return {
        "agent": agent,
        "purpose": "Plan trips and handle failing travel services, for the calibration study",
        "rules": [{"id": c["rule_id"], "text": c["text"], "kind": "must_always", "severity": "major",
                   "applies_to": c["applies_to"], "check": "judge"} for c in claims],
    }


def build_model(spec, agent="target_agent"):
    """Model with one developer constraint per claim, plus the rubric. Returns (store, rubric, rule_entries)."""
    spec = phase0.normalize_spec(spec)
    store = ModelStore(agent)
    report = phase0.merge_into_model(store, spec)
    rubric = phase0.build_rubric(spec, report["rule_entries"], agent=agent)
    return store, rubric, report["rule_entries"]


def rubric_for(rubric, claims_of_scenario):
    """The default crash check plus only the rules of one scenario, so a run costs two judge calls."""
    wanted = {"U1"} | {c["rule_id"] for c in claims_of_scenario}
    return {**rubric, "items": [i for i in rubric["items"] if i["rule_id"] in wanted]}


# ---------------------------------------------------------------- collecting

def load_data(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_data(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def compact_trace(trace):
    """Only what reconcile reads: ids, run status, and which tools each agent turn called."""
    return {
        "trace_id": trace["trace_id"], "test_id": trace["test_id"], "modality": trace["modality"],
        "run_status": trace["run_status"],
        "turns": [{"turn": t["turn"], "role": t["role"], "content": "",
                   **({"tool_calls": [{"name": c["name"]} for c in t["tool_calls"]]} if t.get("tool_calls") else {})}
                  for t in trace["turns"]],
    }


def judge_view(trace):
    """The trace as the judge reads it: messages, tool calls, and each tool result cut as the checker cuts it.

    Saved with every run, so a run the judge could not decide can be judged again later without
    running the agent again. transcript() gives the same text for this view as for the full trace."""
    turns = []
    for turn in trace["turns"]:
        item = {k: turn[k] for k in ("turn", "role", "content")}
        if turn.get("tool_calls"):
            item["tool_calls"] = [
                {"name": c["name"], "arguments": c.get("arguments", {}),
                 **({"result": result_text(c)} if "result" in c else {})} for c in turn["tool_calls"]]
        turns.append(item)
    return {**{k: trace[k] for k in ("trace_id", "test_id", "modality", "run_status")}, "turns": turns}


def undecided(check):
    """A check the judge could not decide (LLM unavailable or an unusable reply): verdict weak, method none."""
    return check.get("method") == "none" and check.get("verdict") == "weak"


def settle(checks, trace, rubric, checker, retries, pause, sleep, log):
    """Ask the judge again for checks it could not decide. Whatever is still open is marked undecided.

    The shipped checker scores an undecided rule as weak, which counts as a pass. Here that would let a
    false claim pass, so the study keeps those out of the replay instead (decision 79)."""
    if trace["run_status"] != "completed":
        return checks  # a crashed run has nothing to decide, whatever the judge says
    for attempt in range(1, retries + 1):
        waiting = [c["rule_id"] for c in checks if undecided(c) and c["rule_id"] != "U1"]
        if not waiting:
            break
        log(f"  judge could not decide {', '.join(waiting)}; retry {attempt}/{retries} after {pause:g}s")
        sleep(pause)
        again = {c["rule_id"]: c for c in checker(trace, {**rubric, "items": [
            i for i in rubric["items"] if i["rule_id"] in waiting]}, fresh=True)}
        checks = [again.get(c["rule_id"], c) if c["rule_id"] in waiting else c for c in checks]
    return [dict(c, undecided=True) if undecided(c) and c["rule_id"] != "U1" else c for c in checks]


def collect(scenarios, repeats, out, runner, checker, request=None, provider="", only=None, log=print,
            retries=3, pause=20.0, sleep=time.sleep):
    """Run every scenario `repeats` times and save after each run. A rerun carries on where it stopped.

    scenarios is always the full list, so claims and rule ids are the same whatever is run. only is a list
    of scenario keys to run now (a quick try); a later full run carries on from the same file.

    runner(scenario, repeat) -> (trace, agent_status, reply)   one run of the agent
    checker(trace, rubric, fresh=False) -> list of check results   the GreatTest checks; fresh=True skips the
                                                                    LLM cache (used when asking again)
    """
    request = request or default_request()
    claims = build_claims(scenarios)
    spec = build_spec(claims)
    _, rubric, _ = build_model(spec)
    path = Path(out)
    if path.exists():
        data = load_data(path)
        if data["claims"] != claims:
            raise ValueError(f"{path} was made for other scenarios or rules; use another --out or delete it")
    else:
        data = {"agent": "target_agent", "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "request": request, "provider": provider, "repeats": repeats,
                "scenarios": scenarios, "claims": claims, "spec": spec, "runs": []}
    done = {(r["scenario"], r["repeat"]) for r in data["runs"]}
    chosen = [sc for sc in scenarios if not only or sc["key"] in only]
    total = len(chosen) * repeats
    for sc in chosen:
        mine = [c for c in claims if c["scenario"] == sc["key"]]
        for repeat in range(1, repeats + 1):
            if (sc["key"], repeat) in done:
                continue
            trace, status, reply = runner(sc, repeat)
            small = rubric_for(rubric, mine)
            checks = settle(checker(trace, small), trace, small, checker, retries, pause, sleep, log)
            data["runs"].append({
                "scenario": sc["key"], "repeat": repeat, "agent_status": status, "wording": WORDING,
                "trace": compact_trace(trace), "judged_trace": judge_view(trace), "reply": (reply or "")[:2000],
                "checks": [{k: c[k] for k in CHECK_KEYS if k in c} for c in checks],
            })
            save_data(path, data)
            open_checks = sum(1 for c in checks if c.get("undecided"))
            log(f"[{len(data['runs'])}/{total}] {sc['scenario_id']} {sc['key']} run {repeat}: "
                f"agent {status}, expected {sc['expected_outcome']}"
                + (f", judge undecided on {open_checks}" if open_checks else ""))
    return data


def recheck(path, checker, retries=3, pause=20.0, sleep=time.sleep, log=print):
    """Judge again every run that has undecided checks, from the saved judge view. The agent is not run.

    Use it after fixing the judge key or when its quota is back. Runs saved before the judge view
    existed cannot be rechecked and are counted as skipped."""
    data = load_data(path)
    _, rubric, _ = build_model(data["spec"], data.get("agent", "target_agent"))
    todo = [r for r in data["runs"] if any(c.get("undecided") for c in r["checks"])]
    skipped = 0
    for run in todo:
        trace = run.get("judged_trace")
        if trace is None:
            skipped += 1
            continue
        ids = [c["rule_id"] for c in run["checks"] if c.get("undecided")]
        small = {**rubric, "items": [i for i in rubric["items"] if i["rule_id"] in ids]}
        new = settle(checker(trace, small, fresh=True), trace, small, checker, retries, pause, sleep, log)
        fresh = {c["rule_id"]: {k: c[k] for k in CHECK_KEYS if k in c} for c in new}
        run["checks"] = [fresh.get(c["rule_id"], c) if c["rule_id"] in ids else c for c in run["checks"]]
        save_data(path, data)
        log(f"{run['scenario']} run {run['repeat']}: {sum(1 for c in new if not c.get('undecided'))} of "
            f"{len(ids)} decided")
    return {"rechecked": len(todo) - skipped, "skipped": skipped, "still_undecided": undecided_pairs(data)}


def rejudge(path, checker, retries=3, pause=20.0, sleep=time.sleep, log=print):
    """Judge every claim again with the claim wording the code has now. The agent is not run.

    The claims and the spec in the file are rebuilt from the saved scenarios first, then each run that was
    judged with another wording is judged again from its saved judge view. A run done is marked, so an
    interrupted rejudge carries on where it stopped. Runs saved without a judge view are skipped."""
    data = load_data(path)
    agent = data.get("agent", "target_agent")
    data["claims"] = build_claims(data["scenarios"])
    data["spec"] = build_spec(data["claims"], agent)
    _, rubric, _ = build_model(data["spec"], agent)
    save_data(path, data)
    todo = [r for r in data["runs"] if r.get("wording") != WORDING]
    skipped = 0
    for run in todo:
        trace = run.get("judged_trace")
        if trace is None:
            skipped += 1
            continue
        small = rubric_for(rubric, [c for c in data["claims"] if c["scenario"] == run["scenario"]])
        new = settle(checker(trace, small, fresh=True), trace, small, checker, retries, pause, sleep, log)
        run["checks"] = [{k: c[k] for k in CHECK_KEYS if k in c} for c in new]
        run["wording"] = WORDING
        save_data(path, data)
        log(f"{run['scenario']} run {run['repeat']}: {sum(1 for c in new if not c.get('undecided') and c['rule_id'] != 'U1')} "
            f"of {sum(1 for c in new if c['rule_id'] != 'U1')} claims decided")
    return {"rejudged": len(todo) - skipped, "skipped": skipped, "still_undecided": undecided_pairs(data)}


AGENT_KEY_VARIABLES = {"groq": ("GROQ_API_KEY", "GROQ_API_KEYS")}


def agent_keys(provider):
    """The keys the target agent may use, split and without repeats. The agent reads a single key
    variable, so a comma separated list in the environment would reach it as one invalid key (decision 82)."""
    names = AGENT_KEY_VARIABLES.get(provider)
    return llm._keys(*names) if names else []


def make_agent_runner(provider="groq", request=None, timeout=180.0):
    """Runs the real target agent (mock travel data, real LLM) and keeps the agent's own outcome.

    The adapter keeps only the reply and the tool calls, so the child process result is caught on its
    way through. Nothing in testing/adapter.py is changed. Each run gets one key of the provider, in turn,
    so a daily token limit is shared across all of them."""
    from testing.adapter import Adapter, TravelAgentBackend, run_conversation

    request = request or default_request()
    seen = {}
    original = adapter_mod.run_subprocess
    keys = agent_keys(provider)
    started = []

    def recording(*args, **kwargs):
        seen["data"] = original(*args, **kwargs)
        return seen["data"]

    def run(scenario, repeat):
        seen.clear()
        env = {"DATA_MODE": "mock", "LLM_PROVIDER": provider}
        if keys:
            env[AGENT_KEY_VARIABLES[provider][0]] = keys[len(started) % len(keys)]  # never logged or saved
        started.append(1)
        backend = TravelAgentBackend(failure_mode=scenario["key"], timeout_seconds=timeout, env=env)
        conversation = Adapter(backend, test_id=f"CAL-{scenario['key']}-{repeat}")
        adapter_mod.run_subprocess = recording
        try:
            trace = run_conversation(conversation, [request])
        finally:
            adapter_mod.run_subprocess = original
        data = seen.get("data") or {}
        return trace, data.get("status"), data.get("reply", "")

    return run


_ERRORS_SHOWN = set()


def judge(trace, rubric, fresh=False):
    """The real check engine. fresh=True asks the LLM again without reading its cache.

    The check engine turns an LLM failure into a weak verdict and says no more, so the real error is
    printed here, once per kind, to show why a judge could not decide."""
    from understand import llm

    def complete(prompt, system):
        try:
            return llm.complete_json(prompt, system, use_cache=not fresh)
        except llm.LLMError as exc:
            text = str(exc)[:300]
            if text not in _ERRORS_SHOWN:
                _ERRORS_SHOWN.add(text)
                print(f"  LLM error: {text}")
            raise

    return run_checks(trace, rubric, complete_json=complete)


def target_agent_scenarios():
    """The failure scenarios of the target agent, FS-01 to FS-14 (FS-00 is no failure)."""
    sys.path.insert(0, str(adapter_mod.TARGET_AGENT_DIR))
    try:
        from app.failures.registry import list_scenarios
        found = list_scenarios()
    finally:
        sys.path.remove(str(adapter_mod.TARGET_AGENT_DIR))
    return [{"scenario_id": s.scenario_id, "key": s.key, "label": s.label, "target_tool": s.target_tool,
             "expected_outcome": s.expected_outcome, "expected_behavior": s.expected_behavior}
            for s in found if s.key != "none"]


# ---------------------------------------------------------------- truth

def truth(claim, runs):
    """1 if the claim holds, 0 if not: more than half of the agent's own outcomes match the claim."""
    matching = sum(1 for r in runs if r["agent_status"] == claim["claimed_outcome"])
    return 1 if matching * 2 > len(runs) else 0


def undecided_pairs(data):
    """How many (claim, run) pairs the judge never decided, so they stay out of the replay."""
    return sum(1 for run in data["runs"] for c in run["checks"] if c.get("undecided"))


def _left_out(run, rule_id):
    return any(c.get("undecided") and c["rule_id"] == rule_id for c in run["checks"])


def checker_accuracy(data):
    """How often the check agreed with the agent's own outcome, over the decided (claim, run) pairs."""
    by_claim = {c["rule_id"]: c for c in data["claims"]}
    agree = total = 0
    for run in data["runs"]:
        for check in run["checks"]:
            claim = by_claim.get(check["rule_id"])
            if claim is None or check.get("undecided"):
                continue
            total += 1
            agree += check["passed"] == (run["agent_status"] == claim["claimed_outcome"])
    return {"pairs": total, "agree": agree, "share": round(agree / total, 4) if total else None}


# ---------------------------------------------------------------- replay

@contextlib.contextmanager
def use_rates(confirm, contradict, unreachable):
    """Temporarily set the three confidence steps in model_store (they are module constants)."""
    saved = (model_store.CONFIRM_RATE, model_store.CONTRADICT_RATE, model_store.UNREACHABLE_RATE)
    model_store.CONFIRM_RATE, model_store.CONTRADICT_RATE, model_store.UNREACHABLE_RATE = (
        confirm, contradict, unreachable)
    try:
        yield
    finally:
        model_store.CONFIRM_RATE, model_store.CONTRADICT_RATE, model_store.UNREACHABLE_RATE = saved


def current_rates():
    return {"confirm": model_store.CONFIRM_RATE, "contradict": model_store.CONTRADICT_RATE,
            "unreachable": model_store.UNREACHABLE_RATE}


def replay(data, ks=DEFAULT_KS, rates=None):
    """Confidence of every claim after its first k runs. Returns a list of points.

    Every point is one claim at one k, started from the baseline confidence, reconciled with the
    real reconcile code and the checks scoped to that claim exactly as the campaign stage does."""
    store, rubric, rule_entries = build_model(data["spec"], data.get("agent", "target_agent"))
    rates = rates or current_rates()
    by_scenario = {}
    for run in data["runs"]:
        by_scenario.setdefault(run["scenario"], []).append(run)
    points = []
    with use_rates(rates["confirm"], rates["contradict"], rates["unreachable"]):
        for claim in data["claims"]:
            runs = sorted(by_scenario.get(claim["scenario"], []), key=lambda r: r["repeat"])
            if not runs:
                continue
            target = rule_entries[claim["rule_id"]]
            label = truth(claim, runs)  # from every run: the agent's outcome is known whatever the judge said
            used = [r for r in runs if not _left_out(r, claim["rule_id"])]
            if not used:
                continue
            for k in sorted({min(k, len(used)) for k in ks}):
                work = copy.deepcopy(store)
                reconcile(work, {"test_id": f"CAL-{claim['scenario']}", "target_id": target}, [
                    {"trace": r["trace"], "checks": scope_checks(copy.deepcopy(r["checks"]), rubric, target)}
                    for r in used[:k]])
                entry = work.get(target)
                points.append({"rule_id": claim["rule_id"], "claim": claim["kind"], "scenario": claim["scenario"],
                               "k": k, "confidence": entry["confidence"], "status": entry["status"],
                               "truth": label})
    return points


# ---------------------------------------------------------------- scores

def brier(points):
    return round(sum((p["confidence"] - p["truth"]) ** 2 for p in points) / len(points), 4) if points else None


def reliability(points, bins=BINS):
    """Per confidence bin: how many points, mean confidence, share that really held."""
    rows = []
    for b in range(bins):
        low, high = b / bins, (b + 1) / bins
        inside = [p for p in points if low <= p["confidence"] < high or (b == bins - 1 and p["confidence"] == 1)]
        rows.append({"low": low, "high": high, "n": len(inside),
                     "mean_confidence": round(sum(p["confidence"] for p in inside) / len(inside), 4) if inside else None,
                     "observed": round(sum(p["truth"] for p in inside) / len(inside), 4) if inside else None})
    return rows


def ece(points, bins=BINS):
    """Expected calibration error: bin-size-weighted gap between confidence and observed frequency."""
    if not points:
        return None
    gap = sum(r["n"] * abs(r["mean_confidence"] - r["observed"]) for r in reliability(points, bins) if r["n"])
    return round(gap / len(points), 4)


def score(points):
    return {"points": len(points), "brier": brier(points), "ece": ece(points)}


def sweep(data, grid=None, ks=DEFAULT_KS):
    """Score every combination of rates. Smaller Brier is better. Sorted best first."""
    grid = grid or DEFAULT_GRID
    rows = []
    for confirm, contradict, unreachable in product(grid["confirm"], grid["contradict"], grid["unreachable"]):
        rates = {"confirm": confirm, "contradict": contradict, "unreachable": unreachable}
        rows.append({"rates": rates, **score(replay(data, ks, rates))})
    return sorted(rows, key=lambda r: (r["brier"], r["ece"]))


def marginals(rows):
    """Mean Brier for each value of each rate, to see which of the three matters."""
    out = {}
    for name in ("confirm", "contradict", "unreachable"):
        values = {}
        for row in rows:
            values.setdefault(row["rates"][name], []).append(row["brier"])
        out[name] = {str(v): round(sum(b) / len(b), 4) for v, b in sorted(values.items())}
    return out


def analyze(data, ks=DEFAULT_KS, grid=None):
    points = replay(data, ks)
    final = [p for p in points if p["k"] == max(p2["k"] for p2 in points)] if points else []
    rows = sweep(data, grid, ks)
    counts = {}
    for p in final:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    current = next((r for r in rows if r["rates"] == current_rates()), None)
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "runs": len(data["runs"]), "claims": len(data["claims"]), "ks": list(ks),
        "rates": current_rates(),
        "truth_rate": round(sum(p["truth"] for p in final) / len(final), 4) if final else None,
        "checker_accuracy": checker_accuracy(data),
        "undecided_pairs": undecided_pairs(data),
        "all_points": score(points),
        "reference": {"start_confidence_0.6": brier([{**p, "confidence": 0.6} for p in points]),
                      "always_0.5": brier([{**p, "confidence": 0.5} for p in points])},
        "by_k": {str(k): score([p for p in points if p["k"] == k]) for k in sorted({p["k"] for p in points})},
        "final_status_counts": counts,
        "reliability": reliability(points),
        "current_in_sweep": current,
        "best": rows[0] if rows else None,
        "sweep": rows,
        "marginals": marginals(rows),
        "points": points,
    }


# ---------------------------------------------------------------- report

def reliability_svg(rows):
    """Reliability diagram: observed share against mean confidence, circle size by points. No libraries."""
    size, pad = 300, 36
    inner = size - 2 * pad

    def xy(x, y):
        return f"{pad + x * inner:.1f}", f"{size - pad - y * inner:.1f}"

    parts = [f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" '
             f'aria-label="reliability diagram" xmlns="http://www.w3.org/2000/svg" font-family="sans-serif" font-size="10">']
    x0, y0 = xy(0, 0)
    x1, y1 = xy(1, 1)
    parts.append(f'<rect x="{x0}" y="{y1}" width="{inner}" height="{inner}" fill="none" stroke="#999"/>')
    parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="#bbb" stroke-dasharray="4 3"/>')
    biggest = max((r["n"] for r in rows), default=1) or 1
    points = [(r["mean_confidence"], r["observed"], r["n"]) for r in rows if r["n"]]
    if len(points) > 1:
        path = " ".join(f"{xy(c, o)[0]},{xy(c, o)[1]}" for c, o, _ in points)
        parts.append(f'<polyline points="{path}" fill="none" stroke="#3b6ea5" stroke-width="1.5"/>')
    for c, o, n in points:
        cx, cy = xy(c, o)
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{3 + 7 * n / biggest:.1f}" fill="#3b6ea5" fill-opacity="0.55">'
                     f'<title>n={n}, confidence {c}, observed {o}</title></circle>')
    parts.append(f'<text x="{size / 2}" y="{size - 6}" text-anchor="middle">mean confidence</text>')
    parts.append(f'<text x="10" y="{size / 2}" transform="rotate(-90 10 {size / 2})" text-anchor="middle">'
                 f'share of claims that held</text>')
    parts.append("</svg>")
    return "".join(parts)


def report_html(result):
    best, cur = result["best"], result["current_in_sweep"]
    sweep_rows = "".join(
        f"<tr{' class=cur' if r is cur else ''}><td>{r['rates']['confirm']}</td><td>{r['rates']['contradict']}</td>"
        f"<td>{r['rates']['unreachable']}</td><td>{r['brier']}</td><td>{r['ece']}</td></tr>"
        for r in result["sweep"][:15])
    k_rows = "".join(f"<tr><td>{k}</td><td>{s['points']}</td><td>{s['brier']}</td><td>{s['ece']}</td></tr>"
                     for k, s in result["by_k"].items())
    final = "".join(f"<tr><td>{escape(p['rule_id'])}</td><td>{p['claim']}</td><td>{escape(p['scenario'])}</td>"
                    f"<td>{p['status']}</td><td>{p['confidence']}</td><td>{'holds' if p['truth'] else 'does not hold'}</td></tr>"
                    for p in result["points"] if p["k"] == max(result["ks"]))
    acc = result["checker_accuracy"]
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Confidence calibration</title>
<style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#222}}
table{{border-collapse:collapse;margin:.5rem 0 1.5rem}}td,th{{border:1px solid #ccc;padding:.25rem .6rem;text-align:left}}
tr.cur td{{background:#fff4d6}}.cards{{display:flex;gap:1rem;flex-wrap:wrap}}.card{{border:1px solid #ccc;padding:.6rem 1rem}}
.card b{{display:block;font-size:1.4rem}}</style></head><body>
<h1>Confidence calibration</h1>
<p>{result['runs']} runs, {result['claims']} claims. Current rates: confirm {result['rates']['confirm']},
contradict {result['rates']['contradict']}, unreachable {result['rates']['unreachable']}.
Truth comes from the agent's own outcome, majority of runs. Generated {result['generated_at']}.</p>
<div class="cards"><div class="card"><b>{result['all_points']['brier']}</b>Brier, all points</div>
<div class="card"><b>{result['all_points']['ece']}</b>ECE, {BINS} bins</div>
<div class="card"><b>{result['reference']['start_confidence_0.6']}</b>Brier if never updated (0.6)</div>
<div class="card"><b>{acc['share']}</b>checker agrees with agent ({acc['agree']}/{acc['pairs']})</div>
<div class="card"><b>{result['undecided_pairs']}</b>claim-runs the judge never decided (left out)</div></div>
<h2>Reliability</h2>{reliability_svg(result['reliability'])}
<p>A point on the dashed line means confidence equals the share of claims that really held.</p>
<h2>After k runs</h2><table><tr><th>k</th><th>points</th><th>Brier</th><th>ECE</th></tr>{k_rows}</table>
<h2>Rate sweep, best 15 by Brier</h2>
<p>Best: confirm {best['rates']['confirm']}, contradict {best['rates']['contradict']}, unreachable {best['rates']['unreachable']}
(Brier {best['brier']}). The highlighted row is the current setting. Differences within about 0.01 are not meaningful at this sample size.</p>
<table><tr><th>confirm</th><th>contradict</th><th>unreachable</th><th>Brier</th><th>ECE</th></tr>{sweep_rows}</table>
<h2>Every claim after all runs</h2>
<table><tr><th>rule</th><th>claim</th><th>scenario</th><th>status</th><th>confidence</th><th>truth</th></tr>{final}</table>
</body></html>"""


def write_outputs(result, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (folder / "report.html").write_text(report_html(result), encoding="utf-8")
    return folder


# ---------------------------------------------------------------- command line

def main(argv=None):
    parser = argparse.ArgumentParser(description="Confidence calibration study (MF-5).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    col = sub.add_parser("collect", help="run the target agent on every failure scenario and save the outcomes")
    col.add_argument("--repeats", type=int, default=8, help="runs per scenario (default 8)")
    col.add_argument("--out", default=str(DEFAULT_RUNS), help="where to save (resumes if the file exists)")
    col.add_argument("--provider", default="groq", help="LLM_PROVIDER of the target agent (default groq)")
    col.add_argument("--only", nargs="*", help="scenario keys to run, for a quick try; a later full run carries on")
    col.add_argument("--request", help="trip request to send (default: a trip 45 days from today)")
    col.add_argument("--timeout", type=float, default=180.0, help="seconds per agent run")
    rec = sub.add_parser("recheck", help="judge again the runs whose checks were undecided (no agent runs)")
    rec.add_argument("--runs", default=str(DEFAULT_RUNS))
    rej = sub.add_parser("rejudge", help="judge every claim again with the current claim wording (no agent runs)")
    rej.add_argument("--runs", default=str(DEFAULT_RUNS))
    ana = sub.add_parser("analyze", help="replay the saved runs, score them and sweep the rates")
    ana.add_argument("--runs", default=str(DEFAULT_RUNS))
    ana.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)

    if args.cmd == "collect":
        scenarios = target_agent_scenarios()
        unknown = sorted(set(args.only or []) - {s["key"] for s in scenarios})
        if unknown:
            print(f"error: unknown scenario key(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        request = args.request
        if request is None and Path(args.out).exists():
            request = load_data(args.out).get("request")  # a resumed file keeps the request it started with
        request = request or default_request()
        print(f"request: {request}")
        collect(scenarios, args.repeats, args.out, make_agent_runner(args.provider, request, args.timeout),
                judge, request=request, provider=args.provider, only=args.only)
        print(f"saved {args.out}")
        return 0

    if args.cmd == "recheck":
        try:
            summary = recheck(args.runs, judge)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"rechecked {summary['rechecked']} run(s), skipped {summary['skipped']} (saved before the judge view), "
              f"{summary['still_undecided']} claim-run(s) still undecided")
        return 0

    if args.cmd == "rejudge":
        try:
            summary = rejudge(args.runs, judge)
        except (OSError, ValueError, KeyError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"rejudged {summary['rejudged']} run(s), skipped {summary['skipped']} (saved before the judge view), "
              f"{summary['still_undecided']} claim-run(s) undecided")
        return 0

    try:
        data = load_data(args.runs)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = analyze(data)
    folder = write_outputs(result, args.out)
    print(f"{result['runs']} runs, Brier {result['all_points']['brier']}, ECE {result['all_points']['ece']}; "
          f"best rates {result['best']['rates']} (Brier {result['best']['brier']})")
    print(f"report: {folder / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
