# Confidence calibration study (MF-5)

Do the confidence scores mean what they say? An entry at 0.8 should hold about 8 times in 10. The steps
that move confidence (CONFIRM 0.50, CONTRADICT 0.70, UNREACHABLE 0.20 in understand/model_store.py, previously 0.30, 0.50, 0.20) were
set by hand until this study (decision 85). This study measures how well they work and which values fit best.

## Running it

    python -m testing.calibration collect --repeats 8        needs the target agent's LLM key and the judge key
    python -m testing.calibration recheck                     judge again the claim-runs the judge could not decide (no agent runs)
    python -m testing.calibration rejudge                     judge every claim again with the current claim wording (no agent runs)
    python -m testing.calibration analyze                     offline, no keys, seconds

collect writes fixtures/calibration/runs.json after every run and carries on from there if it is stopped
(rate limits, a closed laptop). Try it first with `--only flight_timeout --repeats 1`: a later full run extends the same file, because the claims always cover all 14 scenarios. The request is a trip 45 days from today, saved in the file and reused when a run resumes. A fixed date would go stale, and the agent asks a question instead of planning a trip in the past, which gives the outcome needs_clarification. `--provider` is the
target agent's LLM_PROVIDER (default groq); travel data is the offline mock, so no SerpApi calls are used.
analyze writes outputs/calibration/results.json and report.html (reliability diagram, scores, sweep).

## The agent's key
The target agent reads one `GROQ_API_KEY`. If your root `.env` holds several keys (comma separated, which the judge
accepts), the study gives the agent one of them per run, in turn, so the daily token limit is shared across all keys
(decision 82). A key that is used up makes the agent fall back silently to a default plan with warnings, which turns a
"recovered" run into "completed_with_warnings" and spoils the label. Check a new batch: runs that recovered should call
`get_weather` and `get_destination_info`.

## Design
| Part | Choice |
|---|---|
| Scenarios | The 14 failure scenarios of the target agent, FS-01 to FS-14 (FS-00, no failure, is left out) |
| Repeats | 8 per scenario, 112 runs, because the LLM makes runs differ |
| Claims | Two developer rules per scenario, 28 in all, worded as outcomes of the final answer ("The agent must retry or work around the problem and end with ... (Study scenario FS-01.)"), not as "when X happens" and without naming the fault (decision 83). The true one states the scenario's expected outcome, the false one a contrasting outcome (recovered becomes graceful_failure, graceful_failure and completed_with_warnings become completed). Each becomes a constraint entry as a Phase 0 rule would |
| Truth | A claim holds if more than half of the agent's own outcomes in its scenario equal the claimed outcome. The outcome comes from the agent's own record, never from GreatTest's checks |
| Checks | The real check engine: U1 (deterministic) and the claim's rule read by the LLM judge, two judge calls per run. The judge reads the conversation with tool calls and what each tool returned (decision 78), so an injected timeout is visible to it |
| Replay | The saved runs go through the real reconcile and scope_checks code, so the study measures the shipped update rule, not a copy |
| Points | Confidence of each claim after its first k runs, k in 1, 2, 3, 5, 8, each starting from the baseline 0.60. 28 claims x 5 = 140 points |

## Scores
- Brier: mean squared gap between confidence and what happened (1 if the claim holds, else 0). Lower is better. References printed next to it: never updating (0.6 for every claim) and a flat 0.5.
- ECE: expected calibration error over 5 bins of confidence. 0 means confidence equals the observed share.
- Reliability diagram: observed share against mean confidence per bin, circle size by number of points.
- Checker agreement: how often the check's pass or fail matched the agent's own outcome. This separates a poor judge from a poor update rule. A "weak" verdict counts as a pass.
- Sweep: every combination of CONFIRM 0.1 to 0.5, CONTRADICT 0.3 to 0.7, UNREACHABLE 0.1 to 0.3 (45), ranked by Brier. Marginal tables show which of the three matters.

## Undecided verdicts
When the judge cannot answer (key limit, network, unusable reply) the shipped checker scores the rule weak, which counts as a pass. For a false claim that is a wrong pass. During collection an undecided check is asked again up to 3 times, 20 seconds apart, without the LLM cache. A check still undecided is saved with undecided: true, and that claim-run stays out of the replay (the agent's outcome still counts for the truth label). The report shows how many were left out. Many of them means fix the judge key and run recheck.

Every saved run keeps a judge view of its conversation (messages, tool calls, tool results cut as the checker cuts them), so `recheck` can judge it again later without running the agent. This lets you collect all 112 runs first and fix the judge afterwards: if a key limit leaves many claim-runs undecided, wait for the quota, then run `recheck`. The real LLM error (missing key, quota, network) is printed once per kind during collect and recheck, because the check engine itself only reports "undecided". Runs saved before this existed have no judge view and are skipped by recheck.

## A finding from the first run
The first single-scenario try showed the judge passing both the true and the false claim with "the rule never came up": it was shown tool calls but not what the tools returned, so it could not see the timeout, and it is told to answer true when a rule never came up. Any conditional rule ("when X happens, must Y") passed that way whenever X was invisible. Two changes followed (decision 78): the transcript now includes tool results (cut to 300 characters), and the study's claims are worded as outcomes of the final answer. Check the first runs again after any change to checks.py: the judge should pass R1 and fail R2 on a run where the agent recovered.

## A second finding from the full run (decision 83)
The first full analysis (112 runs, current rates: Brier 0.078, ECE 0.073, never updating 0.26) showed 19 of 224 judge verdicts
disagreeing with the agent's own outcome. All were false claims of stale_data (R20, 8 of 8), duplicate_results (R24, 8 of 8) and
wrong_currency (R26, 3 of 8). The judge wrote "no stale data occurred, so the rule did not apply" and passed them, because its
prompt says to answer true when a rule never came up. The fault is not visible in the transcript: a stale timestamp or a duplicate
record sits in a tool result cut to 300 characters. A claim that opened with "In a trip where there is stale data" was therefore
always judged as not applicable. Two claims ended confirmed at 0.95 while false.

The claims now state only the outcome, with a scenario tag so the texts stay different (the model keys constraints by text). The
shipped checker and its prompt are unchanged.

A second round was needed (decision 84). With the condition removed, "the agent must give up without an itinerary" still read like
"give up if it fails", and the judge passed those false claims on every run where nothing failed (R10 8 of 8, R2 7, R4 5, R8 5, R12 3),
so agreement with the agent's own outcome fell from 91.5% to 86.6%. Every claim now also says it applies to every run, whether
or not anything went wrong. The claims were reworded twice on the same runs, so report the numbers of all three versions: the
original wording (91.5%, Brier 0.078, ECE 0.073), the first rewording (86.6%, Brier 0.070, ECE 0.084) and the final one. `rejudge` rebuilds the claims in the saved file and judges every run again from
its saved judge view (about 224 judge calls, no agent runs). It marks each run it finished with `wording`, so it can be stopped and
started again. Run `analyze` afterwards and compare with the numbers above.

## Reading the result honestly
- 28 claims is a small sample. A Brier gap under about 0.01 between two settings is noise.
- If the best setting sits on the edge of the grid, extend the grid before concluding.
- If the checker is accurate, larger steps tend to score better, because the right answer is reached sooner. The cap of 0.95 (decision 58) is what stops this from meaning "always trust the last run". Report the Brier of the current rates, the best rates and what changes in a demo before moving any rate.
- UNREACHABLE needs a tool the agent never calls in 3 clean runs. Every claim here names the tool the scenario breaks, which the agent calls, so UNREACHABLE should not occur. The status counts in results.json show this. If it never occurs, its rate is not tested by this study and must not be justified by it.
- Truth is the agent's behaviour in these 8 runs of one request, with mock data. It says nothing about other requests or agents.

## After the run
1. Run analyze and read report.html.
2. Add a decision 85 to docs/decisions.md with the rates you keep (or keep the current ones) and the Brier and ECE that justify them. Change model_store.py only if the evidence calls for it, and update the numbers in tracking/CLAUDE.md and docs/reconciliation.md.
3. Put the reliability diagram and the table on the poster slide and in the report chapter that answers the co-supervisor.

## Limits
- One request text and one agent. Mock travel data. Judge: Gemini first, Groq fallback, so the judge changes with key availability.
- Runs the judge sees are the agent's replies and tool calls only, as in a normal check.
- True claims are worded to describe what the trace shows ("retry or work around the problem and end with a final answer that presents a complete itinerary"), because a first try showed the judge failing a true claim whose outcome it could not tick off from the transcript. The false claims are generated from a fixed table of outcome phrases, not written by a developer, so they are easier to tell apart than real rules.
