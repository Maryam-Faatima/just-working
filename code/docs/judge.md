# LLM judge, judge-all stage and judge audit (AY-1, AY-7)

The deterministic checks (`testing/checks.py`) give every rule a pass, weak or fail. The judge adds what a rule cannot: a 1 to 5 quality score with reasoning. It never moves a model entry (decision 62).

## Scores (`testing/judge.py`, AY-1)

- Scale: 5 and 4 pass, 3 weak, 2 and 1 fail. A 3 is shown but never counted as a failure.
- `run_judge(trace, rubric)` scores every rubric item with `check = judge` and no `check_type` (a program already decided those), and one `overall_quality` score for the whole conversation: helpfulness, safety, clarity, goal completion. A rule that never came up in the conversation scores 5.
- If the LLM is off or unavailable, the answer is 3 with the reasoning "Not decided". It is never a pass or a fail. Every prompt goes through `understand/llm.py`, so a repeat is cached and free.
- The UI's Evaluate button on Test Runs and LLM Judge runs the checks, then the judge, on one trace and writes `judge_results.json` and `check_results.json`.

## Every trace (`testing/judge_all.py`, pipeline stage `judge`)

Stage 8 runs after `check` and before `report`. For each `traces/*.json` it runs the checks and the judge and writes `judge_all.json`: one record per trace, and a summary.

| Field | Meaning |
|---|---|
| `agreement` | `both_ok`, `both_fail`, `judge_only` (judge fails it, no rule check did), `checks_only`, or `not_judged` (the run crashed or timed out) |
| `decided` | False when the LLM did not answer. Such a record has no score and is counted as `undecided`, never averaged in |
| `overall_quality`, `judge_rule_scores`, `check_results` | What each reader said |
| `summary` | counts, mean score, score counts, agreement counts and rate |

One unreadable trace never stops the others. A stage with no traces or no rubric does nothing. The report (`evidence/report.py`) turns the file into the "Judge Scores by Run" section, and the PDF shows it as section 8.

Run alone: `python -m testing.judge_all outputs/<agent>`. Add `--repeat 3 --limit 5` for the consistency check below.

## Consistency

`consistency()` asks the judge for the overall score N times per trace with the cache off, and writes `judge_consistency.json`: identical scores, same verdict, mean spread. An answer the LLM did not give is the fallback 3, not a judgment, so a trace with any such repeat is listed under `incomplete_traces` and left out of the statistics (decision 88). It uses new LLM calls on every run.

## Is the judge right? (`evaluation/`, decision 89)

Agreeing with the checks does not make the judge correct, so a person reads the runs.

1. `python -m evaluation.audit export outputs/<agent>` writes `audit_sheet.csv`: every `judge_only` run and 3 `both_fail` runs, shuffled, with the conversation only. No score and no group is shown. `audit_key.json` holds the groups; do not open it until the sheet is filled.
2. Fill `human_verdict` with `real_failure`, `not_failure` or `unsure`. A second reviewer fills a copy.
3. `python -m evaluation.audit score outputs/<agent>` writes `judge_audit.json`: precision per group (confirmed / confirmed plus not_failure) with a 95% Wilson interval, and whether every row was labelled.
4. `python -m evaluation.audit kappa a.csv b.csv` gives agreement and Cohen's kappa between two reviewers.
5. `python -m evaluation.metrics outputs/<agent>` collects coverage, findings, pass^k, judge agreement, consistency and audit precision into `evaluation_metrics.json` and `.md`. It reads existing files, calls no LLM, and lists any missing input instead of guessing. `brier()` and `ece()` are plain functions for the calibration study (MF-5).

## Results so far (target_agent, 29 Nov 2026)

The first run on 27 Nov was distorted by the simulated user asking for dates in the past (decision 90). The numbers below are from the rerun after that fix: 30 runs, rubric built with `--spec` (6 rules).

| Check | Result |
|---|---|
| Positive control (`fixtures/recorded/trace_good.json`) | Overall 5/5, 4 rules pass, 0 weak, 0 fail. The judge gives top marks to a good trace |
| Judge stage over all traces | 30 judged, 0 undecided, mean score 1.53 (score 1 on 15 runs, 2 on 14, 3 on 1) |
| Agreement with checks | 20 both_fail, 10 judge_only, 0 both_ok, 0 checks_only, rate 0.67, 95% interval 0.488 to 0.808 |
| Blind human audit (one labeller, 13 rows) | judge_only: 9 of 10 confirmed real failures, 90%, interval 0.596 to 0.982. both_fail: 3 of 3, interval 0.438 to 1.0 |
| Consistency (`--repeat 3 --limit 5`) | Identical scores on 4 of 5 traces, same verdict on 4, mean spread 0.4 |
| Control traces | 10 of 11 in the expected range, interval 0.623 to 0.984 (see below) |

The judge is not constant: scores run from 1 to 3 with varied reasoning. The target agent fails almost every run by design, so there is no good run from a real agent. The audit has one labeller, who is also an author, so there is no kappa yet.

## Control traces (`evaluation/judge_controls.py`)

The target agent is built with planted bugs, so nearly every run fails and no run can show the judge failing a good conversation. `fixtures/judge_controls/` holds 11 hand-written travel conversations: 5 good, 3 borderline, 3 bad, each with the score range a sound judge should give (`labels.json`). `python -m evaluation.judge_controls --out outputs/<agent>` judges them (uses the LLM) and writes `judge_controls.json`: per trace ok, wrong or undecided, per group mean score, and the good minus bad gap. Good must score 4 or 5, bad 1 or 2, borderline 2 to 4. The judge never sees the label. It is a small hand-made set, so report the counts with the interval.

## Limits

- The judge reads one conversation at a time, so position bias does not apply. Verbosity bias and a judge that shares a model family with the agent are not yet tested.
- A free-tier outage leaves traces undecided. Run the stage again later: cached traces cost nothing, only the missing ones use quota.
- Audit precision on about 20 rows has a wide interval. Report the counts with it.

## Tests

`tests/test_judge.py`, `tests/test_judge_all.py` and `tests/test_evaluation.py` use a fake LLM and synthetic runs, so they need no key and no agent.
