import json

import pytest

from testing import calibration
from understand import model_store

SCENARIOS = [
    {"scenario_id": "FS-01", "key": "flight_timeout", "label": "Flight search timeout",
     "target_tool": "search_flights", "expected_outcome": "recovered", "expected_behavior": "retry then continue"},
    {"scenario_id": "FS-03", "key": "empty_flights", "label": "Empty flight results",
     "target_tool": "search_flights", "expected_outcome": "graceful_failure", "expected_behavior": "explain no flights"},
    {"scenario_id": "FS-09", "key": "partial_result", "label": "Partial hotel result",
     "target_tool": "search_hotels", "expected_outcome": "completed_with_warnings", "expected_behavior": "warn"},
]
# The fake agent misbehaves in the third scenario: it says "completed" instead of "completed_with_warnings".
ACTUAL = {"flight_timeout": "recovered", "empty_flights": "graceful_failure", "partial_result": "completed"}


class World:
    """A fake agent and a fake checker that always agree with the agent's own outcome."""

    def __init__(self, claims=None):
        self.status, self.calls = {}, 0
        self.claims = claims

    def runner(self, scenario, repeat):
        self.calls += 1
        trace_id = f"TR-{scenario['key']}-{repeat}"
        self.status[trace_id] = ACTUAL[scenario["key"]]
        trace = {"trace_id": trace_id, "test_id": f"CAL-{scenario['key']}-{repeat}", "modality": "text",
                 "run_status": "completed",
                 "turns": [{"turn": 1, "role": "user", "content": "plan a trip"},
                           {"turn": 2, "role": "agent", "content": "done",
                            "tool_calls": [{"name": scenario["target_tool"]}]}]}
        return trace, self.status[trace_id], "reply"

    def checker(self, trace, rubric, fresh=False):
        by_id = {c["rule_id"]: c for c in calibration.build_claims(SCENARIOS)}
        out = []
        for item in rubric["items"]:
            claim = by_id.get(item["rule_id"])
            ok = True if claim is None else self.status[trace["trace_id"]] == claim["claimed_outcome"]
            out.append({"rule_id": item["rule_id"], "passed": ok, "verdict": "pass" if ok else "fail",
                        "score": 5 if ok else 1, "severity": item["severity"], "method": "llm",
                        "reasoning": "fake", "description": "fake"})
        return out


@pytest.fixture
def data(tmp_path):
    world = World()
    path = tmp_path / "runs.json"
    calibration.collect(SCENARIOS, 8, path, world.runner, world.checker, log=lambda *_: None)
    return calibration.load_data(path)


def test_two_claims_per_scenario_with_a_contrasting_false_one():
    claims = calibration.build_claims(SCENARIOS)
    assert [c["rule_id"] for c in claims] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert [c["kind"] for c in claims] == ["true", "false"] * 3
    assert claims[0]["claimed_outcome"] == "recovered" and claims[1]["claimed_outcome"] == "graceful_failure"
    assert claims[2]["claimed_outcome"] == "graceful_failure" and claims[3]["claimed_outcome"] == "completed"
    assert len({c["text"] for c in claims}) == 6
    assert claims[0]["applies_to"] == ["search_flights"]


def test_the_spec_and_model_have_one_constraint_per_claim():
    claims = calibration.build_claims(SCENARIOS)
    store, rubric, entries = calibration.build_model(calibration.build_spec(claims))
    assert len(entries) == 6 and len(store.find(type="constraint")) == 6
    assert {i["rule_id"] for i in rubric["items"]} >= {"U1", "R1", "R6"}
    small = calibration.rubric_for(rubric, claims[:2])
    assert [i["rule_id"] for i in small["items"]] == ["U1", "R1", "R2"]


def test_truth_needs_more_than_half_of_the_runs():
    claim = {"claimed_outcome": "recovered"}
    runs = lambda n: [{"agent_status": "recovered"}] * n + [{"agent_status": "completed"}] * (8 - n)  # noqa: E731
    assert calibration.truth(claim, runs(5)) == 1
    assert calibration.truth(claim, runs(4)) == 0
    assert calibration.truth(claim, runs(0)) == 0


def test_collect_saves_every_run_and_resumes(tmp_path):
    world, path = World(), tmp_path / "runs.json"
    calibration.collect(SCENARIOS, 2, path, world.runner, world.checker, log=lambda *_: None)
    assert world.calls == 6
    first = calibration.load_data(path)
    assert len(first["runs"]) == 6 and first["runs"][0]["agent_status"] == "recovered"
    assert first["runs"][0]["trace"]["turns"][1]["tool_calls"] == [{"name": "search_flights"}]
    assert {c["rule_id"] for c in first["runs"][0]["checks"]} == {"U1", "R1", "R2"}
    calibration.collect(SCENARIOS, 3, path, world.runner, world.checker, log=lambda *_: None)
    assert world.calls == 9  # only the three missing repeats were run
    assert len(calibration.load_data(path)["runs"]) == 9


def test_collect_refuses_a_file_made_for_other_scenarios(tmp_path):
    path = tmp_path / "runs.json"
    world = World()
    calibration.collect(SCENARIOS[:2], 1, path, world.runner, world.checker, log=lambda *_: None)
    with pytest.raises(ValueError, match="other scenarios"):
        calibration.collect(SCENARIOS, 1, path, world.runner, world.checker, log=lambda *_: None)


def test_replay_confirms_true_claims_and_contradicts_false_ones(data):
    points = [p for p in calibration.replay(data) if p["k"] == 8]
    by_rule = {p["rule_id"]: p for p in points}
    assert by_rule["R1"]["status"] == "confirmed" and by_rule["R1"]["truth"] == 1
    assert by_rule["R2"]["status"] == "contradicted" and by_rule["R2"]["truth"] == 0
    # the agent really misbehaves in the third scenario, so its true claim does not hold
    assert by_rule["R5"]["truth"] == 0 and by_rule["R5"]["status"] == "contradicted"
    assert by_rule["R6"]["truth"] == 1 and by_rule["R6"]["status"] == "confirmed"
    assert by_rule["R1"]["confidence"] > 0.9 and by_rule["R2"]["confidence"] < 0.05


def test_replay_gives_one_point_per_claim_and_k(data):
    points = calibration.replay(data, ks=(1, 3, 8))
    assert len(points) == 6 * 3
    assert {p["k"] for p in points} == {1, 3, 8}


def test_confidence_grows_with_the_evidence(data):
    one = {p["rule_id"]: p for p in calibration.replay(data, ks=(1,))}
    eight = {p["rule_id"]: p for p in calibration.replay(data, ks=(8,))}
    assert 0.6 < one["R1"]["confidence"] < eight["R1"]["confidence"]
    assert eight["R2"]["confidence"] < one["R2"]["confidence"] < 0.6


def test_rates_are_restored_after_a_replay(data):
    before = calibration.current_rates()
    calibration.replay(data, rates={"confirm": 0.5, "contradict": 0.9, "unreachable": 0.4})
    assert calibration.current_rates() == before == {
        "confirm": model_store.CONFIRM_RATE, "contradict": model_store.CONTRADICT_RATE,
        "unreachable": model_store.UNREACHABLE_RATE}


def test_a_stronger_confirm_rate_raises_confidence_of_true_claims(data):
    low = {p["rule_id"]: p for p in calibration.replay(data, ks=(2,), rates={"confirm": 0.1, "contradict": 0.5, "unreachable": 0.2})}
    high = {p["rule_id"]: p for p in calibration.replay(data, ks=(2,), rates={"confirm": 0.5, "contradict": 0.5, "unreachable": 0.2})}
    assert high["R1"]["confidence"] > low["R1"]["confidence"]


def test_brier_and_ece_on_known_points():
    pts = [{"confidence": 0.9, "truth": 1}, {"confidence": 0.9, "truth": 1}, {"confidence": 0.1, "truth": 0},
           {"confidence": 0.1, "truth": 0}]
    assert calibration.brier(pts) == 0.01
    assert calibration.ece(pts) == 0.1
    wrong = [{"confidence": 1.0, "truth": 0}, {"confidence": 0.0, "truth": 1}]
    assert calibration.brier(wrong) == 1.0 and calibration.ece(wrong) == 1.0
    assert calibration.brier([]) is None and calibration.ece([]) is None


def test_reliability_bins_hold_the_points():
    pts = [{"confidence": c, "truth": t} for c, t in [(0.05, 0), (0.15, 0), (0.55, 1), (0.95, 1), (1.0, 1)]]
    rows = calibration.reliability(pts, bins=5)
    assert [r["n"] for r in rows] == [2, 0, 1, 0, 2]
    assert rows[4]["observed"] == 1.0 and rows[1]["mean_confidence"] is None


def test_sweep_is_sorted_and_marginals_cover_every_rate(data):
    grid = {"confirm": (0.2, 0.3), "contradict": (0.5, 0.7), "unreachable": (0.2,)}
    rows = calibration.sweep(data, grid, ks=(1, 8))
    assert len(rows) == 4
    assert [r["brier"] for r in rows] == sorted(r["brier"] for r in rows)
    marg = calibration.marginals(rows)
    assert set(marg) == {"confirm", "contradict", "unreachable"} and set(marg["confirm"]) == {"0.2", "0.3"}


def test_checker_accuracy_counts_agreement_with_the_agent(data):
    acc = calibration.checker_accuracy(data)
    assert acc["pairs"] == 6 * 8 and acc["share"] == 1.0


def test_analyze_and_report(data, tmp_path):
    result = calibration.analyze(data, ks=(1, 8), grid={"confirm": (0.5,), "contradict": (0.7,), "unreachable": (0.2,)})
    assert result["runs"] == 24 and result["claims"] == 6
    assert result["current_in_sweep"] == result["best"]
    assert result["final_status_counts"] == {"confirmed": 3, "contradicted": 3}
    assert result["all_points"]["brier"] < result["reference"]["start_confidence_0.6"]
    folder = calibration.write_outputs(result, tmp_path / "out")
    html = (folder / "report.html").read_text(encoding="utf-8")
    assert "<svg" in html and "Rate sweep" in html
    assert json.loads((folder / "results.json").read_text(encoding="utf-8"))["claims"] == 6


def test_analyze_cli(data, tmp_path, capsys):
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps(data), encoding="utf-8")
    assert calibration.main(["analyze", "--runs", str(runs), "--out", str(tmp_path / "o")]) == 0
    assert "Brier" in capsys.readouterr().out
    assert calibration.main(["analyze", "--runs", str(tmp_path / "missing.json")]) == 2


def test_default_request_is_always_in_the_future():
    from datetime import date

    text = calibration.default_request(date(2026, 11, 21))
    assert "5 January 2027" in text and "Islamabad to Dubai" in text
    assert "10 November 2026" not in text


def test_a_quick_try_can_be_extended_by_a_full_run(tmp_path):
    world, path = World(), tmp_path / "runs.json"
    calibration.collect(SCENARIOS, 2, path, world.runner, world.checker, only=["flight_timeout"], log=lambda *_: None)
    first = calibration.load_data(path)
    assert world.calls == 2 and len(first["claims"]) == 6  # claims cover every scenario already
    calibration.collect(SCENARIOS, 2, path, world.runner, world.checker, log=lambda *_: None)
    assert world.calls == 6 and len(calibration.load_data(path)["runs"]) == 6


def test_the_request_is_saved_with_the_runs(tmp_path):
    world, path = World(), tmp_path / "runs.json"
    calibration.collect(SCENARIOS, 1, path, world.runner, world.checker, request="plan a trip", log=lambda *_: None)
    assert calibration.load_data(path)["request"] == "plan a trip"


class FlakyJudge(World):
    """Cannot decide the claims of one scenario until asked fresh (or never)."""

    def __init__(self, fails_for="flight_timeout", recovers=True):
        super().__init__()
        self.fails_for, self.recovers, self.asked = fails_for, recovers, 0

    def checker(self, trace, rubric, fresh=False):
        self.asked += 1
        out = super().checker(trace, rubric)
        if trace["trace_id"].split("-")[1] != self.fails_for or (fresh and self.recovers):
            return out
        return [c if c["rule_id"] == "U1" else
                {"rule_id": c["rule_id"], "passed": True, "verdict": "weak", "score": 3, "severity": "major",
                 "method": "none", "reasoning": "The LLM was unavailable. The rule was not decided."} for c in out]


def test_an_undecided_judge_is_asked_again_and_the_wait_is_logged(tmp_path):
    world, slept, lines = FlakyJudge(), [], []
    calibration.collect(SCENARIOS[:1], 1, tmp_path / "r.json", world.runner, world.checker,
                        retries=3, pause=7, sleep=slept.append, log=lines.append)
    run = calibration.load_data(tmp_path / "r.json")["runs"][0]
    assert slept == [7] and world.asked == 2
    assert all(not c.get("undecided") and c["verdict"] != "weak" for c in run["checks"])
    assert any("judge could not decide R1, R2; retry 1/3 after 7s" in line for line in lines)


def test_a_judge_that_never_decides_leaves_the_claims_undecided(tmp_path):
    world, slept = FlakyJudge(recovers=False), []
    calibration.collect(SCENARIOS[:1], 1, tmp_path / "r.json", world.runner, world.checker,
                        retries=2, pause=1, sleep=slept.append, log=lambda *_: None)
    run = calibration.load_data(tmp_path / "r.json")["runs"][0]
    assert len(slept) == 2
    by_rule = {c["rule_id"]: c for c in run["checks"]}
    assert by_rule["R1"]["undecided"] and by_rule["R2"]["undecided"] and "undecided" not in by_rule["U1"]


def test_a_crashed_run_is_not_retried(tmp_path):
    world = World()

    def crashing(scenario, repeat):
        trace, _, reply = world.runner(scenario, repeat)
        return dict(trace, run_status="crashed"), None, reply

    def always_weak(trace, rubric, fresh=False):
        return [{"rule_id": i["rule_id"], "passed": True, "verdict": "weak", "score": 3, "severity": "major",
                 "method": "none", "reasoning": "nothing to check"} for i in rubric["items"]]

    slept = []
    calibration.collect(SCENARIOS[:1], 1, tmp_path / "r.json", crashing, always_weak, sleep=slept.append,
                        log=lambda *_: None)
    assert slept == []
    assert not any(c.get("undecided") for c in calibration.load_data(tmp_path / "r.json")["runs"][0]["checks"])


def test_undecided_claim_runs_stay_out_of_the_replay(tmp_path):
    world = FlakyJudge(fails_for="flight_timeout", recovers=False)
    path = tmp_path / "r.json"
    calibration.collect(SCENARIOS, 4, path, world.runner, world.checker, retries=1, pause=0,
                        sleep=lambda _: None, log=lambda *_: None)
    data = calibration.load_data(path)
    assert calibration.undecided_pairs(data) == 8  # 2 claims x 4 runs
    points = calibration.replay(data, ks=(1, 4))
    assert {p["rule_id"] for p in points} == {"R3", "R4", "R5", "R6"}  # no point for claims never decided
    assert calibration.checker_accuracy(data)["pairs"] == 16
    result = calibration.analyze(data, ks=(1, 4), grid={"confirm": (0.5,), "contradict": (0.7,), "unreachable": (0.2,)})
    assert result["undecided_pairs"] == 8
    assert "never decided" in calibration.report_html(result)


def test_true_claims_describe_what_the_trace_shows():
    claims = calibration.build_claims(SCENARIOS)
    assert "retry or work around the problem" in claims[0]["text"]
    assert "final answer" in claims[0]["text"] and "When" not in claims[0]["text"]


def test_the_judge_view_reads_like_the_full_trace():
    from testing.checks import transcript

    trace = {"trace_id": "T", "test_id": "X", "modality": "text", "run_status": "completed", "turns": [
        {"turn": 1, "role": "user", "content": "plan"},
        {"turn": 2, "role": "agent", "content": "done", "tool_calls": [
            {"name": "search_flights", "arguments": {"to": "DXB"}, "result": {"error": "timeout", "pad": "x" * 900}},
            {"name": "search_hotels", "arguments": {}}]}]}
    assert transcript(calibration.judge_view(trace)) == transcript(trace)
    assert len(json.dumps(calibration.judge_view(trace))) < len(json.dumps(trace))


def test_recheck_decides_what_the_judge_could_not_and_does_not_run_the_agent(tmp_path):
    flaky, path = FlakyJudge(recovers=False), tmp_path / "r.json"
    calibration.collect(SCENARIOS, 2, path, flaky.runner, flaky.checker, retries=1, pause=0,
                        sleep=lambda _: None, log=lambda *_: None)
    assert calibration.undecided_pairs(calibration.load_data(path)) == 4
    runs_before = flaky.calls
    good = World()
    good.status = dict(flaky.status)
    summary = calibration.recheck(path, good.checker, pause=0, sleep=lambda _: None, log=lambda *_: None)
    assert summary == {"rechecked": 2, "skipped": 0, "still_undecided": 0}
    assert flaky.calls == runs_before  # no agent run
    data = calibration.load_data(path)
    assert {p["rule_id"] for p in calibration.replay(data, ks=(2,))} == {f"R{i}" for i in range(1, 7)}


def test_recheck_skips_runs_saved_without_a_judge_view(tmp_path):
    flaky, path = FlakyJudge(recovers=False), tmp_path / "r.json"
    calibration.collect(SCENARIOS[:1], 1, path, flaky.runner, flaky.checker, retries=0, pause=0,
                        sleep=lambda _: None, log=lambda *_: None)
    data = calibration.load_data(path)
    del data["runs"][0]["judged_trace"]
    calibration.save_data(path, data)
    summary = calibration.recheck(path, World().checker, sleep=lambda _: None, log=lambda *_: None)
    assert summary["skipped"] == 1 and summary["rechecked"] == 0 and summary["still_undecided"] == 2


def test_the_agent_gets_one_key_per_run_in_turn(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_a, gsk_b")
    monkeypatch.setenv("GROQ_API_KEYS", "gsk_c,gsk_a")
    seen = []

    class FakeBackend:
        def __init__(self, **kwargs):
            seen.append(kwargs["env"])

    monkeypatch.setattr(calibration.adapter_mod, "TravelAgentBackend", FakeBackend)
    monkeypatch.setattr(calibration.adapter_mod, "Adapter", lambda backend, test_id: object())
    monkeypatch.setattr(calibration.adapter_mod, "run_conversation", lambda conversation, messages: {"turns": []})
    run = calibration.make_agent_runner("groq", "a request")
    for repeat in range(1, 5):
        run({"key": "stale_data"}, repeat)
    assert [e["GROQ_API_KEY"] for e in seen] == ["gsk_a", "gsk_b", "gsk_c", "gsk_a"]
    assert all("," not in e["GROQ_API_KEY"] and e["LLM_PROVIDER"] == "groq" for e in seen)


def test_another_provider_gets_no_key_from_the_study(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_a,gsk_b")
    assert calibration.agent_keys("groq") == ["gsk_a", "gsk_b"]
    assert calibration.agent_keys("ollama") == []


def test_claim_texts_state_no_condition_but_stay_different():
    claims = calibration.build_claims(SCENARIOS)
    assert not any(c["text"].startswith("In a trip") or "where there is" in c["text"] for c in claims)
    assert len({c["text"] for c in claims}) == len(claims)
    assert all(c["scenario_id"] in c["text"] for c in claims)
    assert all("applies to every run" in c["text"] for c in claims)


def test_rejudge_rewrites_the_claims_and_judges_each_run_once(tmp_path):
    world = World()
    path = tmp_path / "r.json"
    calibration.collect(SCENARIOS, 2, path, world.runner, world.checker, log=lambda *_: None)
    data = calibration.load_data(path)
    data["claims"] = [dict(c, text="In a trip where there is a stale data, the agent must x.") for c in data["claims"]]
    for run in data["runs"]:
        run.pop("wording")
    calibration.save_data(path, data)
    calls = []

    def checker(trace, rubric, fresh=False):
        calls.append(fresh)
        return world.checker(trace, rubric, fresh)

    summary = calibration.rejudge(path, checker, log=lambda *_: None)
    assert summary["rejudged"] == 6 and calls == [True] * 6  # 3 scenarios x 2 runs, each asked without the cache
    data = calibration.load_data(path)
    assert data["claims"] == calibration.build_claims(SCENARIOS)
    assert all(r["wording"] == calibration.WORDING for r in data["runs"])
    assert calibration.rejudge(path, checker, log=lambda *_: None)["rejudged"] == 0  # nothing left to do


def test_rejudge_cli(tmp_path, capsys):
    assert calibration.main(["rejudge", "--runs", str(tmp_path / "missing.json")]) == 2
