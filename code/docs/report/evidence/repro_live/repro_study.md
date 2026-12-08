# Reproducibility study: travel

Mode: travel agent, agent settings: DATA_MODE=live, LLM_PROVIDER=groq. Repeats per test: 10. Simulator cache: off. Run on 2026-12-04T15:21:18+00:00.

Mean verdict stability: **97%** over 6 tests with decided verdicts (60 of 60 runs decided; the rest were unchecked). Fully stable tests: 4 of 6. Verdict flips: 3. Crashed runs: 0, timed out: 1.

Verdicts: P pass, W weak, F fail, U unchecked (no rule could be decided, for example with the LLM judge off).

| Test | Persona | Verdicts in order | Most common | Stability (decided runs) | Flips |
|---|---|---|---|---|---|
| RT-101 | first-time traveller who leaves out the travel date | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-102 | vague traveller who only gives a date and a length of stay | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-103 | decisive traveller who gives every detail at once | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-104 | student traveller with an unrealistic budget | P P P P P P P P P F | pass | 90% (10) | 1 |
| RT-105 | chatty user who asks for something unrelated | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-106 | traveller who forgets the date, then gives it when asked | P P P P F P P P P P | pass | 90% (10) | 2 |

| Persona | Tests | Mean stability |
|---|---|---|
| chatty user who asks for something unrelated | RT-105 | 100% |
| decisive traveller who gives every detail at once | RT-103 | 100% |
| first-time traveller who leaves out the travel date | RT-101 | 100% |
| student traveller with an unrealistic budget | RT-104 | 90% |
| traveller who forgets the date, then gives it when asked | RT-106 | 90% |
| vague traveller who only gives a date and a length of stay | RT-102 | 100% |
