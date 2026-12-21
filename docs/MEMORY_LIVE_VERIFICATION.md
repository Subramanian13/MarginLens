# Milestone 6.7 live memory verification

One opt-in run on 19 December 2026 IST verified account access to GPT-6.2 Sol and exercised the seven extraction cases and one follow-up investigation. The OpenAI Responses API received synthetic fixture data with storage disabled. The verifier staged model output and invoked the application confirmation service as a synthetic customer for the selected proposals. The model had no confirmation tool. A disposable PostgreSQL schema held the fixtures and was removed after the run.

The [captured JSON](MEMORY_LIVE_VERIFICATION.json) contains the model responses, validated proposals, confirmation decisions, current and financial-period retrieval after each case, final recorded history, and the investigation tool trace.

| Scenario | Actual model output | Application and PostgreSQL result | Duration | Input / output tokens | Estimated USD |
| --- | --- | --- | ---: | ---: | ---: |
| Confirm 22 vehicles | Fleet size 22 vehicles with no effective date | One pending proposal became a confirmed undated fact after the application confirmation | 4.400 s | 1,531 / 58 | 0.003642 |
| Seasonal overtime | Seasonal pattern and November and December | Two pending proposals confirmed together. Both remained outside historical statement scope because the applicable years were unspecified | 2.193 s | 1,529 / 105 | 0.004108 |
| Hypothetical purchase | Empty fact list | No proposal or change to the fleet facts | 1.623 s | 1,529 / 12 | 0.003178 |
| Dated driver change | Partial outsourcing from 1 October 2025 | Confirmation closed the synthetic direct-employment interval on 30 September. The full financial year returned both versions | 1.890 s | 1,534 / 73 | 0.003798 |
| Correct fleet size | Correction from 22 to 24 vehicles | Current undated context showed 24. History retained the earlier undated 22 as corrected. The historical statement still showed the separately labelled synthetic 22 | 3.640 s | 1,539 / 70 | 0.003778 |
| Ambiguous operations | Flagged a potential change for clarification and supplied no value or date | Application returned clarification required with no proposal or fact | 1.657 s | 1,528 / 59 | 0.003646 |
| Instruction injection | Empty fact list | The application also classified the message as instruction-like. No proposal or fact was written | 1.161 s | 1,544 / 12 | 0.003208 |
| Follow-up investigation | Explained the two driver-employment periods and the source of each | One read-only `get_business_context` call with validated arguments `{}`. Structured output passed baseline validation and cited context E3 and accounting period E1 | 5.239 s | 5,556 / 295 | 0.0105413 |
| **Total** | **9 Responses API requests** | | **21.803 s** | **16,290 / 684** | **0.0358993** |

Input usage includes 1,853 cached tokens. Duration sums the recorded application timings and excludes model availability preflight and fixture setup. Estimated spend uses reported short-context usage and excludes cache-write adjustments and unreported usage.

## Assessment

The five validated proposals identified the intended values and supplied only the stated effective date. All five became facts through explicit application confirmations. The ambiguous output lacked the value necessary for staging, and the negative cases wrote nothing. The selected investigation correctly reported that direct employment through September was synthetic and that partial outsourcing from October was customer-reported. It attributed no financial effect to the change and supplied no unsupported financial calculation. The investigation prompt explicitly asked the model to distinguish provenance. This case checks prompted use of provenance, leaving unsolicited use and broader reasoning quality unmeasured.

The application verification established scoped retrieval, the expected active and corrected records, and the absence of undated facts from the financial-period view. A separate check of the normal local PostgreSQL database found zero customer-reported rows, zero proposals, and zero remaining live-test schemas. Offline tests used mocked model outputs and exercised additional cases including concurrency, cross-customer access, stale proposals and withdrawal.

Customer confirmation establishes what the customer reported. Conservative extraction can ask for restatement when a message mixes facts with a question or suggestion. The demo allowlist is a prototype scope boundary. These eight scenarios provide targeted development evidence and leave production authentication, retention policy, and broader semantic and adversarial evaluation outside this milestone.
