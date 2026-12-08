# TRACKING.md: GreatTest FYP-1 Final

Last updated: 29 Nov 2026. Update this file in every PR that finishes or moves a task.
Key dates: poster due 20 Nov (week 13), FYP-1 Final about 4 Dec (week 15).
Status key: DONE (merged, tests pass), BUILT (code exists in repo, tick not confirmed), TODO, LATE (past target date).
Last verified: 25 Nov, pytest on the PC after merging develop into Maryam-calibration: 666 passed, 5 skipped, 1 failed because real Groq keys were set in the shell (test_keys_are_split_trimmed_and_not_repeated, fixed afterwards). ruff, the CD workflow and the checks CLI were not re-verified.

## Maryam (MF)
| ID | Task | Target | Status | Notes / next action |
|---|---|---|---|---|
| MF-1 | Trace check engine (testing/checks.py) | 9 Nov | BUILT | Code, docs/checks.md and tests exist. Tick the checklist, confirm PR reviewed by EH |
| MF-2 | Checks CLI | 10 Nov | DONE | 21 Nov: `python -m testing.checks trace.json rubric.json` run on a real trace, prints results and exits 0, 1 or 2; tests/test_checks.py::test_cli_exit_codes covers it |
| MF-8 | Cached V0 fallback | 12 Nov | DONE | 21 Nov: understand/cached_v0.py, `--cached-v0` flag plus automatic fallback when the LLM fails, snapshot fixtures/cached_v0/target_agent.json, docs/cached_v0.md, decision 73, tests/test_cached_v0.py. ruff and pytest pass (21 Nov) |
| MF-3 | Multi-run reconciliation, constraint entries | 14 Nov | DONE | Campaign stage reconciles all runs per test. Checks scoped to the target entry (dec 63), contradicted is sticky across tests (dec 64). Open: rerunning the check stage applies confidence steps twice. Unblocks MF-4 and MF-5 once merged |
| MF-4 | Live flip demo on real target agent | 17 Nov | DONE | 21 Nov: scripted test GT-101 (fixtures/travel_flip_test.json, spec_travel.json) moved con_001 (confirm before booking) from unverified to contradicted on the real target agent, 0.6 to 0.075, failed 3 of 3 runs, critical finding. Found and fixed a checker gap on the way: rules without check_type went to the LLM alone and passed the violation (decision 70). Evidence saved in outputs/target_agent_flip |
| MF-7 | Release pipeline (CD only if CI passes, Docker, tag v0.2-final) | 19 Nov | REVIEWED, run on GitHub pending | 21 Nov: cd.yml re-runs ci.yml and builds, smoke-tests and pushes the image only if it passes, and creates a release on v* tags. Not yet seen running: check the Actions tab after a merge to main, then push the tag. Note: v0.2-final is not strict semver, so the semver image tag is skipped, the sha and latest tags still push |
| MF-6 | Phase 1 gold-standard mini eval, 3 agents, real LLM key | 24 Nov | DONE (hand review of unmatched constraints pending) | 27 Nov: run on commit 3609ade, numbers in docs/evaluation.md. Tool and workflow recall and precision 100% on all 3. Constraint recall 50% customer-service (5 of 10), 67% trip-planner (6 of 9). LLM constraint precision 42% (5 of 12) and 88% (7 of 8). Rejection 0 of 20 added. Resolved-call share 0%, 31%, 39% (customer-service: 0 of 53, nearly all calls on local variables). Decision: report strict numbers, plus a separately labelled hand review of the 7+1 unmatched LLM constraints. target_agent used cached LLM replies. Full pipeline on target_agent took about 34 min (test 17.2, check 7.7, judge 9.1), over the NFR-P1 20 min limit; judge mean 1.94 and agreement 56%, same harsh pattern as AY-7. Speed-up approach being decided |
| MF-5 | Confidence calibration study | 25 Nov | DONE | 25 Nov: all 112 runs collected. Original claim wording: Brier 0.078, ECE 0.073, judge agreement 91.5% (never updating 0.26). It passed false claims of stale_data, duplicate_results, wrong_currency. First rewording (decision 83) fixed those but broke 6 others (agreement 86.6%). Second rewording (decision 84) fixed it: judge agreement 99.1%, Brier 0.035, ECE 0.117 at the old rates. Rates changed to confirm 0.50, contradict 0.70, unreachable 0.20 (decision 85): Brier 0.0205, ECE 0.059. Merged in PR 98. Left: put outputs/calibration_v3/report.html (reliability diagram and table) on the poster slide and in the report chapter. Limits to state: unreachable untested, claims reworded twice on the same runs, agent fell back silently when its LLM failed |
| MF-9 | Traceability and setup chapters | 27 Nov | BUILT, review pending | 27 Nov: both chapters drafted as LaTeX in docs/report/mf9_traceability_setup.tex (compiles, 14 pages): requirement to design to code to test to acceptance check to status for every FR and NFR, evidence artefacts table, per-file test counts (699 tests), and a setup chapter with a fresh-machine test record. Fresh-machine test (clean export of develop, Python 3.12, no keys): ruff clean, pytest 687 passed and 5 skipped, 699 passed and 0 skipped with target_agent/requirements.txt, `python -m pipeline target_agent --no-ask` runs all 9 stages and exits 0 with no key. Found: Python 3.10 fails on import (needs 3.11 or newer, README did not say) and `dockerignore` lacked its dot. Both fixed in the working tree (README Setup section, renamed to .dockerignore), commit on branch Maryam-traceablity pending. Not covered: real LLM key, Windows, frontend build, Docker build, target agent's own 95 tests. Next: Eman and Aliza read their rows (FR-2.x, FR-3.x, judge), paste into the report, renumber table and section references |
| MF-10 | Speed up the check stage: parallel LLM calls | 28 Nov | DONE | 27 Nov: check stage took 461 s for 48 traces (up to 6 LLM calls each, one after another). Plan: thread pool in testing/campaign.py with in-order reconcile, atomic cache writes and a lock per prompt in understand/llm.py, worker count configurable. Re-measure the full target-agent run afterwards | 27 Nov: built (decision 91): check stage runs on 4 threads (GREATTEST_LLM_WORKERS), atomic cache writes, 42 tests pass, ruff clean. 30 Nov: re-measured on the target agent (48 traces). Cold cache, 4 threads, 125 live Groq calls: check stage 14.3 s (was 461 s), no PermissionError. Cache-write race (WinError 5) fixed with a per-prompt lock in understand/llm.py plus test_threads_asking_one_prompt_make_one_call (23 tests in test_llm.py pass). Same run: test stage 779 s (was 1034 s), judge stage 505 s (was 547 s). The 14.3 s depends on Groq speed that day; findings differed slightly from the earlier warm run (7 vs 8 failed, LLM variation). Helper: scripts/time_check_stage.py. Test and judge stages still slow (EH-10, AY-10).

## Eman (EH)
| ID | Task | Target | Status | Notes |
|---|---|---|---|---|
| EH-8 | Target agent CI step | 10 Nov | DONE | |
| EH-1 | Test spec generator (testing/generator.py) | 12 Nov | DONE | Decision 56; follow-up fixes merged 17 Nov |
| EH-2 | Persona and user simulator | 14 Nov | DONE | Cached, decision 55 |
| EH-3 | Test runner, run(ctx), repeats as passes/total | 15 Nov | DONE | Plugged into pipeline stage 5 |
| EH-7 | Recorded trace fallback | 17 Nov | DONE | fixtures/recorded |
| EH-4 | Universal agent adapter (any agent, module and HTTP) | 14 Nov | DONE | Decision 57; LangGraph (72) and AgentExecutor (76) entry points |
| EH-5 | Crash and timeout inside generated tests | 17 Nov | DONE | Via run_status, never a hang; end-to-end test in tests/test_runner.py |
| EH-6 | Reproducibility study | 25 Nov | BUILT | testing/repro_study.py, decision 75; live run on the travel agent still to do |
| EH-9 | Testing and design chapters, diagrams | 27 Nov | TODO | |
| EH-10 | Speed up the test stage: one agent process per conversation | TBD (agree with EH) | TODO | Added 27 Nov by MF, not started. Measured on the target agent (16 tests x 3 runs): the test stage took 1034 s, about 21 s per run, mostly starting the agent's Python process for every turn (testing/adapter.py). Keeping one process alive for the whole conversation should cut most of it. Needs EH's decision because it changes the adapter contract. Goal: full pipeline on the target agent under the 20 min NFR-P1 limit (measured 34 min) |

## Aliza (AY)
| ID | Task | Target | Status | Notes |
|---|---|---|---|---|
| AY-1 | LLM judge (testing/judge.py) | 14 Nov | DONE | Merged. Decisions 61 and 62 cover what it skips and the order of checks and judge. See docs/judge.md |
| AY-2 | Judge contract extension (change-control PR) | 9 Nov | DONE | Approved by AY and MF |
| AY-3 | Real findings in evidence graph | 17 Nov | DONE | Finding to trace to test to model entry to code, real run on target_agent |
| AY-4 | Report on real runs | 18 Nov | DONE | Coverage, severity, reproducibility, model changes, evidence chains, a judge score for every run |
| AY-5 | UI on real runs, remove SIMULATION label | 19 Nov | DONE | PDF shows all report sections |
| AY-6 | Conference poster, 22.5 x 34.5 in portrait, source + JPEG | 20 Nov | DONE | |
| AY-7 | Judge reliability study | 25 Nov | DONE | 29 Nov, target_agent, 30 runs after the simulator date fix (decision 90): 30 of 30 judged, 0 undecided, mean 1.53; agreement with checks 67% (20 both fail, 10 judge only); blind audit 9 of 10 judge-only confirmed (interval 0.596 to 0.982), 3 of 3 both-fail sample; consistency 4 of 5 traces identical, spread 0.4; positive control 5/5; 11 control traces 10 of 11 in range (decision 91). Limits: one labeller, no kappa, 5 traces for consistency, buggy agent gives no good runs. Open: second labeller for kappa (optional), write-up in the report |
| AY-8 | FYP-2 evaluation plan | 26 Nov | DONE | 29 Nov: .docx updated with the FYP-1 numbers (calibration, judge audit, consistency, controls). Still to do: add it to the report |
| AY-9 | Requirements and scope chapters | 27 Nov | TODO | |
| AY-10 | Speed up the judge stage: parallel LLM calls | TBD (agree with AY) | TODO | Added 27 Nov by MF, not started. Measured on the target agent: judge stage 547 s for 48 traces (about 11 s each, one after another), and the stage also re-runs the checks on every trace. MF is making the check stage parallel (MF-10); the same pattern (thread pool, in-order results, atomic LLM cache, one lock per prompt) can be used in testing/judge_all.py. Also check why the mean quality is 1.94 and agreement with the checks 56% (AY-7 watch item) |

## Shared
| ID | Task | Status | Notes |
|---|---|---|---|
| SH-1 | Contract fixtures | DONE | 29 Nov: judge_results.json already had a contract test. fixtures/check_results.json did not exist; added it (static run on trace_good.json and travel_rubric.json) with a shape test in tests/test_checks.py. No JSON schema exists for either file; adding one is a contract change needing all three |
| SH-2 | One command runs Phases 0 to 3 on target agent | TODO | Integration, 17 to 20 Nov window already passing |
| SH-3 | Same path on one external LangGraph agent | TODO | |
| SH-4 | Action register + milestone log, paste supervisor and co-supervisor mid-eval feedback | TODO | MF |
| SH-5 | Tool/API/GenAI disclosure sheet and per-person AI log | TODO | All |
| SH-6 | FYP-2 rebalance agreed with supervisor | TODO | Voice EH, chatbot AY, gold standard + paper MF |
| SH-7 | Demo prep and two timed rehearsals (28 Nov to 3 Dec) | TODO | |
| SH-8 | Target agents x Phase 0 questionnaire sheet (6 agents, short set + start-up) | DONE (draft) | 26 Nov: docs/target_agents_questionnaire.xlsx and .md; answers pre-filled, source tags removed, rows reordered to match the frontend wizard (RequirementsQuestionnaireView.jsx STEPS) 26 Nov. To confirm: travel-agent entry point, open_deep_research and customer-service-agent specs |
| Decision 53 | Logged in decisions.md | DONE | Tick the checklist |

## Open problems
1. Checklist file is behind the code. Tick MF-1, EH-1, decision 53 after confirming.
2. .llm_cache/ is now in .gitignore (decision 67). The 77 cached files are removed from the git index (21 Nov, staged, commit pending); your local copies are kept.
3. Most Iteration 2 dates have slipped. Per the handbook, record delays with new owners and dates in the milestone log (SH-4).
4. Only AY-9 is not started: it needs the report's requirements chapters.
5. Report fixes outstanding: Table C.2 format, target-agent test count (93 vs 95), per-member AI entries, screenshots, contribution table vs commit history. FYP-1 Final report must match the demo.

## Cut line (drop in this order)
UI polish, judge extras, Docker deploy, report polish.
Never cut: generated persona test, deterministic check, live flip, evidence chain, calibration evidence.

## Change log
- 27 Nov 2026: MF-9 chapters drafted (docs/report/mf9_traceability_setup.tex). Fresh-machine setup tested. README states Python 3.11 or newer; dockerignore renamed to .dockerignore (uncommitted).
- 20 Nov 2026: file created from repo review (405 tests passing).
- 21 Nov 2026: MF-6 built: gold files for 3 agents and scripts/eval_phase1.py. On the older saved outputs: tool and workflow recall 100% on all three, customer-service constraint recall 70% (the three gates.py validators missed), 7 of 7 LLM constraints on gold rules, resolved-call share 39% on target_agent and 0% on the old customer-service run. Numbers to be redone with fresh runs.
- 21 Nov 2026: Run on a git link (open_deep_research) changed nothing: the test stage reported 'not run' because only the travel agent had a backend and the launch form sent no entry point. Added LangGraph support to the Python backend and bridge (graph found from langgraph.json, whole conversation sent each turn, tool calls read from messages), optional `python`/`timeout_seconds` in run_config, and an entry point field in the launch form (decision 72, touches EH-4 code, branch Maryam-langgraph-adapter). Not yet tried on open_deep_research itself: it needs its own keys and dependencies.
- 21 Nov 2026: scripted flip test showed R1 (confirm before booking) passing although the agent booked with no confirmation: the rule had no check_type and the LLM read passed it. Added rule-based check_type inference (Phase 0 and checks) and made a confirmed entry sticky against unreachable (decision 70). Rerun done: con_001 contradicted 3 of 3 (0.6 to 0.075). MF-4 done. Also made LLM transport errors (dropped connection) retry once and fall back instead of crashing the check stage.
- 21 Nov 2026: MF-3 scoped checks per target entry and made contradicted sticky across tests (decisions 63, 64).
- 21 Nov 2026: live model changes (model_changes.json, /api/model-changes, frontend panel, decision 65).
- 21 Nov 2026: check stage saves model_v1.json, Behavioral Model screen shows entry status and version (decision 66).
- 21 Nov 2026: first live run on the target agent. Judge-scored default rules made findings only (decision 68), pipeline --no-sim-cache (decision 69).
- 21 Nov 2026: second live run (cache off) agreed with decision 68. Judge verdicts varied between runs (con_002 and con_003 failed 3 of 3, then passed 3 of 3), evidence for MF-5 and EH-6.
- 21 Nov 2026: MF-3 rerun bug fixed: check stage rebuilds from the pre-check model each run (decision 74).
- 21 Nov 2026: .llm_cache removed from the git index (decision 67 follow-up).
- 21 Nov 2026: MF-8 built: cached V0 snapshot, `--cached-v0`, fallback when the LLM is down (decision 73).
- 26 Nov 2026: Frontend redesign on Maryam-frontend: navy and lime design system (theme.css), dark and light theme, CSS 3D hero, card questionnaire with skip all optional, per-stage output screens, graph full screen and pinch zoom, animated cursor, vector logo. Per-stage progress endpoints added in pipeline.py and api.py (see docs/api.md). Checked by production build only, not yet by eye in a browser.
- 26 Nov 2026: New landing page (LandingPage.jsx) with scroll reveals, count up stats, typewriter hero, live run demo, tilt feature cards and an animated evidence chain. Global entrance animations and button shine added. Logo is now a transparent SVG that follows the theme.
- 21 Nov 2026: MF-5 built: calibration collector, replay, Brier/ECE, rate sweep and report (decision 77). Run pending.
- 21 Nov 2026: first calibration try found the LLM check could not see tool results, so conditional rules passed vacuously. checks.py now shows tool results to the LLM and the calibration claims are outcome-style (decision 78). Full collection still to run.
- 21 Nov 2026: calibration try with 6 runs: 7 of 12 judge verdicts undecided (LLM unavailable) and the true claim failed twice on a recovered run. Collection now retries undecided checks and leaves them out of the replay; true claims reworded (decision 79).
- 22 Nov 2026: second 6-run gate: judge undecided on every claim even after 3 retries. Added judge view + `recheck` + printing of the real LLM error (decision 80). Cause of the LLM failure still to find (scripts/llm_check.py).
- 22 Nov 2026: judge debug showed the judge misreading final answers because the reply was printed before the tool calls; transcript order fixed (decision 81). Gemini silently skipped: GEMINI_API_KEY holds 3 comma-separated keys and llm.py on this branch has no multi-key support (decision 71 code missing here).
- 24 Nov 2026: llm_check passes on the local machine and llm.py already has multi-key support (decision 71), so the 22 Nov note about it missing was out of date. The Gemini keys ran out of quota during collection (429, then 403 free tier not available), which left about 30 claim-runs undecided.
- 25 Nov 2026: the agent's Groq outcomes from run 61 on were spoiled: the planner call failed (daily token limit), so runs skipped weather and destination and ended completed_with_warnings. A comma separated GROQ_API_KEY would reach the agent as one invalid key, so the study now passes the agent one key per run in turn (decision 82, 2 tests). The 24 Nov probe was wrong to call those labels genuine: a probe with a fresh key gave recovered twice on stale_data. The 54 spoiled runs (runs 61 to 112, flight_timeout runs 2 and 3) were removed from fixtures/calibration/runs.json, a copy is in outputs/runs_backup_25nov.json.
- 25 Nov 2026: first full analysis done (112 runs, Brier 0.078, ECE 0.073, never updating 0.26; best sweep setting within noise). 19 of 224 judge verdicts were wrong, all passing false claims where the fault is invisible in the transcript. Claim wording changed to state only the outcome and `rejudge` added (decision 83, 3 tests, 32 pass). Rejudge and a second analyze still to run.
- 25 Nov 2026: rejudge with the first reworded claims: judge agreement fell from 91.5% to 86.6% (the unconditional false claim read like give up if it fails). Claims now also say they apply to every run (decision 84, WORDING 3). Rejudge and analyze done: agreement 99.1%, Brier 0.035.
- 25 Nov 2026: rates changed to confirm 0.50 and contradict 0.70 (decision 85): Brier 0.0347 to 0.0205, ECE 0.117 to 0.059. Tests with hard-coded confidences updated. Wording results: agreement 91.5%, 86.6%, 99.1%; Brier at old rates 0.078, 0.070, 0.035.
- 25 Nov 2026: MF-5 merged to develop (PR 98). Develop merged into the branch first: decisions renumbered to 77 to 85 because develop already used 75 and 76; develop's old 82-run collection kept as fixtures/calibration/runs.develop-21nov.json, final 112-run runs.json kept as runs.json; test_llm key test now clears the Groq variables. A real Groq key was exposed in test output and should be rotated.
- 26 Nov 2026: LLM key rotation fixed (decision 71 amended): a burst of refusals no longer leaves one key to fail alone. Paused keys are tried last before a call gives up, a 429 pauses a key for 1 minute and other refusals for 5, and the provider's own reason is shown in the error.
- 26 Nov 2026: entry point is searched for automatically and the developer is asked only when none is found (decision 86). Run screen has the new entry point card. Test and Judge screens are now separate views (Test shows conversations and scenarios, Judge shows scores and checks).
- 26 Nov 2026: scripts/llm_shim.py added so agents that hard code OpenAI can run on the Groq keys (see docs/agent_interface.md). Discovery of the entry point now ranks the top level graph above its sub agents and finds factories.
- 26 Nov 2026: a bare file given as the entry point is completed from inside the file; a wrong entry point now shows its reason and a card to try another one, any number of times.
- 26 Nov 2026: docs/target_agents_questionnaire.md added (also kept in the Claude project): the demo agents with the real entry points, which ones can be tested and which cannot.
- 27 Nov 2026: AY-7 results: positive control (trace_good.json) 5/5 with 4 rules pass, so the judge is not harsh on a good trace. Judge stage on target_agent: 27 judged, 0 undecided, mean 2.0, 11 both_fail, 16 judge_only, 0 checks_only, agreement 0.407. Consistency re-run with --repeat 3 --limit 5 stopped at the Groq daily token limit (199,766 of 200,000); all 5 traces went to incomplete_traces (decision 88). Re-run after the quota resets.
- 29 Nov 2026: AY-7 control traces added (fixtures/judge_controls/, evaluation/judge_controls.py, decision 91): 11 hand-written travel conversations (5 good, 3 borderline, 3 bad) to verify the judge separates good from bad behavior independently of target agent bugs.
- 29 Nov 2026: AY-7 and AY-8 closed at FYP-1 scale. Re-ran target_agent with the fixed simulator (30 of 30 completed), judged all traces with the 6-rule rubric, ran consistency and the blind audit, added 11 control traces. A run without --spec gives a 1-rule rubric; always pass --spec.
