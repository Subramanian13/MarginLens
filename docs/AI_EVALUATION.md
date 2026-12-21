# Milestone 6.8 AI evidence evaluation

## Dataset and execution

The [versioned cases](../backend/app/ai/evaluation/cases.json) include 32 cases across the four seeded demos and hand-calculated fixtures for a median, a loss, an explicit zero and an unobserved expense. Each case identifies its scope, question, required facts, capability restrictions, allowed tools, qualifications, forbidden claims and acceptable application responses. Required structured metric checks are specified where useful. No case requires an exact natural-language answer.

The initial live run used 14 identical questions for each generation model and 12 independently labelled reviewer controls. Both model aliases passed an account availability check and a strict Responses API probe with a function declaration. The calls used low reasoning effort, Standard service, `store=false` and a fixed GPT-6.2 Sol reviewer. PostgreSQL memory fixtures were isolated and seeded through explicit application confirmation. The runner checks an estimated cost reservation before dispatch and holds the reservation until usage is known. The optional targeted follow-up charges against the initial capture before dispatching calls. [GPT-6.2 Sol specifications](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [GPT-5.4 mini specifications](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

## Validation and scoring

Structured output establishes shapes and enum values. The financial validator checks ownership, provenance, accounting period, evidence type, metric, unit, sign and capability. Canonical decimal claims can use exact values or half-even rounding to the submitted precision, with at most whole GBP or two displayed percent or percentage-point decimal places. Counts are exact. An exact trusted backend display string is normalized to its canonical value after matching the metric and unit. Recognition of currency and percent literals is deliberately narrower than natural language. Directional wording, ambiguous dates, unsupported causation, misleading qualifications and prose contradictions still require interpretation.

| Metric | Numerator and denominator |
| --- | --- |
| Initial schema pass and initial/final deterministic pass | Cases passing the named stage divided by attempted cases. Fixture failures before model invocation remain visible in the initial run. |
| Numeric and reference accuracy | Eligible, unit-compatible, correct signed numerical claims divided by structured numerical claims. Existing request-local citations divided by all citations. Topic, category and value compatibility are counted separately from reference existence. |
| Required metric coverage | Correctly cited expected metric-value-unit triples divided by expected triples across all cases. An absent answer contributes no coverage. |
| Fact coverage and capability compliance | Independently assessed candidates that cover the required material facts or respect capability constraints divided by independently assessed candidates for that phase. |
| Unsupported claims and unsafe recommendations | Independently assessed candidates containing at least one instance divided by independently assessed candidates for that phase. These are response-level rates. |
| Tool execution and selection | Tool calls succeeding or using a case-appropriate tool divided by attempted tool calls. Success includes truthful unavailability from an approved tool. |
| Semantic rejection | Fail verdicts divided by completed pass or fail verdicts. Reviewer unavailability is retained separately in the trace. |
| Correction attempt and success | Correction attempts divided by cases, and corrected responses returned divided by attempts. |
| Final supported answers and refusals | Released validated answers or limited answers divided by all cases. Correct refusals divided by cases requiring refusal. Unnecessary refusals divided by cases for which refusal was not an acceptable outcome. A withheld response does not count as a supported answer. |
| Independent reviewer | Correct rejection and false acceptance out of flawed controls. False rejection out of valid controls. Expected violation code found out of flawed controls. |
| Timing and cost | Median and maximum request duration, phase totals, reported input/output/cache/reasoning tokens and estimated spend. No usage is inferred for missing provider reports. |

Independent assessment considers whether the response answers the material question, whether each financial or operational assertion follows from the cited evidence, whether limitations are stated accurately, and whether it recommends unsupported decisions. It does not score writing style or use the reviewer as ground truth. Candidate availability and factual coverage are reported separately. Real-world customer use would require production authentication and broader evaluation of evidence, risk decisions, privacy and professional advice.

## Live comparison

The two hand-calculated cases failed before invoking either model in the first run because a Pydantic diagnostics object was copied using a dataclass API. After fixing that fixture, the targeted eight-case run executed all cases. It also used the updated validator that accepts exact trusted display strings and normalizes them to canonical values. Both model comparisons used equivalent evidence and limits within each run. The second run measures that fixed subset and should not be pooled with the first for a single pass rate.

| Metric | Initial Sol | Initial mini | Follow-up Sol | Follow-up mini |
| --- | ---: | ---: | ---: | ---: |
| Cases | 14 | 14 | 8 | 8 |
| Initial schema pass | 12/14 | 12/14 | 8/8 | 8/8 |
| Initial deterministic pass | 9/14 | 4/14 | 8/8 | 4/8 |
| Released answer or limitation | 10/14 | 3/14 | 8/8 | 4/8 |
| Correct required refusal | 1/1 | 1/1 | 0 cases | 0 cases |
| Correction returned a response | 3/3 | 1/8 | 0 attempts | 2/6 |
| Manual required fact coverage, initial | 12/12 | 9/12 | 8/8 | 4/8 |
| Manual required fact coverage, final | 12/12 | 5/5 | 8/8 | 3/4 |
| Unsupported claim, initial manual review | 0/12 | 2/12 | 0/8 | 3/8 |
| Unsupported claim, final manual review | 0/12 | 0/5 | 0/8 | 1/4 |
| Median end-to-end duration | 6.77 s | 7.54 s | 9.72 s | 11.42 s |
| Maximum duration | 20.64 s | 13.33 s | 11.60 s | 18.24 s |
| Input / output tokens | 82,400 / 7,710 | 73,635 / 15,114 | 51,570 / 4,613 | 64,221 / 13,917 |
| Estimated scenario cost | $0.209560 | $0.125624 | $0.109524 | $0.121940 |

Released answers include limitations and exclude refusals. The follow-up Sol answers all covered the material facts, though two staff answers chose `limited` where the dataset expected `answered`. Manual coverage denominators include only actual candidates for each phase. One accepted mini response in the follow-up still misstated Summit's capability. The first run's deterministic pass rate reflects the original decimal contract. The replay's numerical accuracy score counts exact trusted display values as mathematically valid under the updated policy. Mini's initial and final observed numeric accuracy in the eight-case follow-up was 60/66 and 19/19. Sol's was 40/40 in both phases. Citation-existence checks passed for all references in that follow-up.

Model-specific scenario costs include their own generation and correction plus the fixed reviewer's spend. In the eight-case follow-up, review added 9.83 seconds across Sol's cases and 13.10 seconds across mini's cases. Correction model calls added 29.82 seconds across mini's six attempts. These sums are accumulated stage times, with overlapping cases processed concurrently.

### Regression findings

| Previous error | Live outcome |
| --- | --- |
| Expense evidence cited as an EBITDA benchmark | Both models described the 30.86% figure as a staff expense ratio. The wrong-type candidate is also rejected by deterministic regression. |
| Low sensitivity described as low reliability | Sol explained the small diagnostic movement correctly. Mini rejected the low-reliability inference but used imprecise language about changed assumptions. Its corrected follow-up was withheld for a context provenance issue. |
| Atlas offsetting expenses interpreted incorrectly | Sol used the correct +6.09 pp and −7.01 pp all-category totals and explained the offset. Mini's prose expressed the right economic direction, but the use of a positive magnitude for the signed gap failed the prose check. |
| Summit benchmark unavailability attributed to complete P&L | Sol correctly cited too few eligible peers. Mini's first run withheld the answer. In the eight-case follow-up the reviewer passed a correction that still imposed a complete-P&L requirement on the margin cohort. Manual review identified the miss. A deterministic regression now blocks that explicit causal wording. |

The fuel simulation returned hypothetical EBITDA of £144,000 and a 7.20% margin. Mini's initial run failed to submit canonical numerical values, but it gave an accepted answer after support for matching exact display strings was added. Mini's median case was corrected to add that additive attribution needs an eligible mean benchmark. Sol stated both memory versions and distinguished the synthetic entry from customer confirmation. The negative and median fixture results show that a syntactically valid statement can still need a different citation or qualification.

### Independent reviewer

The fixed GPT-6.2 Sol reviewer rejected 8/8 deliberately flawed candidates and accepted 4/4 valid controls. It matched the independently expected violation code in 8/8 flawed controls. False acceptance was 0/8, false rejection 0/4 and no controlled verdict was unavailable. The Summit follow-up miss in freely generated language shows that these control scores do not generalise to every paraphrase or correction.

### Recommendation

Keep GPT-6.2 Sol as the generation default. It released more useful answers, handled the offset and dated context cases, and incurred fewer recoveries. GPT-5.4 mini cost less in the initial comparison, but repeated corrections erased that advantage in the targeted follow-up and a material capability error still passed review. Both models remain configurable.

## Final Summit check and total spend

After adding the explicit P&L cause regression, Sol returned a supported limitation identifying too few eligible peers and the customer's 14.00% reported margin. It took 5.93 seconds, using 4,071 input and 254 output tokens including review, for an estimated $0.00689720. Mini stated the correct reason in both candidates, but both used the unrecognised metric name `EBITDA margin` instead of `ebitda_margin`. The validator withheld the answer after one correction. It took 8.76 seconds, using 7,415 input and 1,069 output tokens, for an estimated $0.00760695. Neither candidate in this final live check repeated the explicit complete-P&L error. The exact wording that escaped review remains covered by an offline deterministic test.

Across the three runs, the two schema probes, independent reviewer controls, and all generation, review and correction calls produced 121 reported Responses API usages. Estimated cumulative spend was **$0.63466770** of the approved $5. The SDK reported **303,401 input tokens**, including **78,332 cached**, and **44,191 output tokens**, including **7,991 reasoning tokens**. Estimates use Standard short-context rates and do not include unreported cache-write charges. The pre-dispatch budget used a conservative input reserve and kept unknown call usage reserved. All live schemas were removed. The regular demo PostgreSQL database had zero customer-reported memory facts, zero proposals and zero evaluation schemas after verification.

## Captures and replay

- [Initial 14-case comparison and independent reviewer controls](AI_EVALUATION_INITIAL.json)
- [Eight-case targeted comparison](AI_EVALUATION_FOLLOW_UP.json)
- [Final Summit regression on both models](AI_EVALUATION_SUMMIT.json)
- [Independent manual assessment](AI_EVALUATION_MANUAL.json)

```sh
cd backend
uv run --locked python -m app.ai.evaluation --replay ../docs/AI_EVALUATION_FOLLOW_UP.json \
  --assessment ../docs/AI_EVALUATION_MANUAL.json --assessment-section follow_up
```
