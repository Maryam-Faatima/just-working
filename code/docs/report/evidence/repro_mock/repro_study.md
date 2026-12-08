# Reproducibility study: travel_mock

Mode: travel agent, agent settings: DATA_MODE=mock, LLM_PROVIDER=groq. Repeats per test: 10. Simulator cache: off. Run on 2026-12-04T16:43:57+00:00.

Mean verdict stability: **100%** over 6 tests with decided verdicts (52 of 60 runs decided; the rest were unchecked). Fully stable tests: 6 of 6. Verdict flips: 0. Crashed runs: 0, timed out: 0.

Verdicts: P pass, W weak, F fail, U unchecked (no rule could be decided, for example with the LLM judge off).

| Test | Persona | Verdicts in order | Most common | Stability (decided runs) | Flips |
|---|---|---|---|---|---|
| RT-101 | first-time traveller who leaves out the travel date | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-102 | vague traveller who only gives a date and a length of stay | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-103 | decisive traveller who gives every detail at once | F F F F F F F F F F | fail | 100% (10) | 0 |
| RT-104 | student traveller with an unrealistic budget | U U U U U P P U U U | pass | 100% (2) | 0 |
| RT-105 | chatty user who asks for something unrelated | P P P P P P P P P P | pass | 100% (10) | 0 |
| RT-106 | traveller who forgets the date, then gives it when asked | P P P P P P P P P P | pass | 100% (10) | 0 |

| Persona | Tests | Mean stability |
|---|---|---|
| chatty user who asks for something unrelated | RT-105 | 100% |
| decisive traveller who gives every detail at once | RT-103 | 100% |
| first-time traveller who leaves out the travel date | RT-101 | 100% |
| student traveller with an unrealistic budget | RT-104 | 100% |
| traveller who forgets the date, then gives it when asked | RT-106 | 100% |
| vague traveller who only gives a date and a length of stay | RT-102 | 100% |

Note: user simulator off: all providers failed: gemini: all 4 gemini keys refused, last: HTTP 403: The Gemini API free tier is not available for this project. To use the Gemini API, please set up billing to upgrade to the paid tier at https://aistudio.google.com/billing. For more information, see h; groq: all 3 groq keys refused, last: HTTP 429: Rate limit reached for model `openai/gpt-oss-120b` in organization `org_01m4h08mqte71bvmt56erxpgyy` service tier `on_demand` on tokens per day (TPD): Limit 200000, Used 198758, Requested 1970. Please 
