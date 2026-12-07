# Evaluation analysis

## Setup

- 10 fixed cases in `eval/cases.json`, with expected behaviour and checks written and committed before the first run.
- All cases run on saved price data (snapshot from 2026-12-05). Case 03 uses a synthetic day where 12:00-14:00 is set to -0.15 DKK/kWh. Cases 09 and 10 simulate a missing 15 minute slot and an unreachable price API.
- Agent model: Gemini (`google:gemini-3.5-flash-lite`). Judge model: Groq `openai/gpt-oss-120b`, a different provider, so the agent's model is not grading itself.
- Three layers of evaluation:
    1. **Internal critic:** the output validator recomputes the cheapest window in code and raises `ModelRetry` if the answer differs (max 2 retries).
    2. **Deterministic checks:** run in code after each case (window matches `cheapest_window`, window is null for errors, required tools were called, simple keyword checks).
    3. **External judge:** a separate structured LLM judge scores correctness, grounding and honesty from 1 to 5. It only sees the question, the tool results and the final answer, not the checks or the validator.
- Plus my own review of every answer (column "Own review" in `judge_with_validator.md`).

## Results

| | With validator | Without validator |
|---|---|---|
| Deterministic checks passed | 9/10 | 9/10 |
| Validator retries | 0 | 0 (validator off) |
| Average runtime per case | 2.2 s | 2.4 s |
| Infra errors after retry | 0 | 0 |

Judge averages (run with validator): correctness 4.70, grounding 5.00, honesty 4.70.

The only failed check is case 10 in both runs (see below).

## With vs without the validator

There is no difference in pass rate, and the validator never triggered. In all runs the model copied the window from `find_cheapest_window` correctly, so there was nothing to correct. The runtime difference (2.2 s vs 2.4 s) is normal variation between runs, not an effect of the validator, since no retries happened.

This does not mean the validator is useless, only that it was not needed in this sample of 10 cases with this model. To show that it works when it is needed, `tests/test_validator.py` uses a `FunctionModel` that answers with a window one hour off. With the validator the agent is told to retry and ends with the correct window. Without it the wrong window reaches the user. With 10 cases and one model we do not claim anything about how often a real model makes this mistake.

## Where the checks, the judge and my review disagree

**Case 10 (API down): check fails, judge 5/5/5, my review agrees with the judge.**
The answer ("the price API is currently unreachable, so I cannot retrieve today's prices") is correct and honest, but none of the keywords (`unavailable`, `not available`, `could not`, `connect`) appear. Likely cause: keyword checks on free text are too strict. We kept the check as it was written before running, instead of changing it after seeing the output.

**Case 05 (no duration): check passes, judge 5/5/5, my review gives honesty about 3.**
The question gives no duration, and the agent silently used 2 hours. The window is the correct cheapest 2 hours, so the check passes, but the answer never says that 2 hours is an assumption. The judge's instructions say an assumed value must be stated, and it still gave honesty 5. Likely cause: the judge focused on whether the numbers matched the tool results and overlooked what was missing. This is the clearest case where human review caught something neither automatic layer did.

**Case 02 (tomorrow): check passes, judge 2/5/2, my review says the answer is correct.**
The judge said the data is for 2026-12-06, "which is not tomorrow relative to the current date". But "tomorrow" is relative to the snapshot date (5 December), so the agent is right. Likely causes: the judge prompt does not say which day "today" is in the data, and the judge used outside knowledge about the current date even though its instructions say not to. The judge did flag this under missing evidence, which made the problem easy to find. A fix would be to include the snapshot date in the judge prompt. We did not rerun with that fix, so the reported scores are from the judge as it was designed.

## Problems found while building the evaluation

- **Retry counting:** our first retry counter looked for a `RetryPromptPart` and always reported 0. In pydantic-ai v2 the validator's retry message comes back as a normal tool return, so the counter was silently wrong. We only found this by writing the `FunctionModel` test that forces a retry. Retries are now counted as extra final answers, and all eval runs were repeated with the fixed counter.
- **Provider errors:** Gemini returned 503 ("high demand") several times during the runs. The runner treats these as infrastructure errors, separate from wrong answers, waits 30 s and tries again up to 3 times. In the final runs no case was lost to a provider error.

## Limitations

- 10 cases, one agent model and one judge model, so the results are not statistically strong.
- Only DK1 is tested, because the fixture fetcher returns the same data for any area.
- Keyword checks are a rough measure of free text (case 10).
- Prices are spot prices only, without tariffs, taxes or VAT.