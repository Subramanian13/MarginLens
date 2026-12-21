# Milestone 6.10 final browser verification

Headless Chrome 159 exercised the refined application. The live API used GPT-6.2 Sol for generation and review, a disposable schema, and a pre-dispatch estimated budget of $1. The normal deterministic application was verified separately with AI disabled. [Captured synthetic responses and runtime metrics](FINAL_BROWSER_VERIFICATION.json)

| Check | Observed result |
| --- | --- |
| Meridian overview | The comparison showed 5.00% versus 11.10%. The concise insight explained that staff contributed most, with fuel and other expenses widening the gap and maintenance offsetting part of it. The initial semantic verdict failed and a reviewed correction was released. |
| Staff investigation | The released response compared staff costs and referred to confirmed partial driver outsourcing. It distinguished the accounting difference from causality and proposed further records to investigate. |
| Fuel hypothetical | A 10% reduction yielded £144,000 hypothetical EBITDA and a 7.20% margin, a £44,000 difference and 2.20 percentage-point increase. The browser handed the 10% input to the deterministic simulator. |
| Explicit business memory | The staged driver-employment change was reviewed and confirmed separately, effective 1 October 2025. The dashboard counted extraction and confirmation separately. |
| Oakfield | The live response retained the margin comparison and identified unavailable detailed P&L. The first browser assertion missed the phrase “profit and loss”. A targeted rerun recognised the wording and captured the limitation. |
| Atlas | The deterministic view showed a 0.92 percentage-point margin advantage and exposed the opposing expense contributions. The earlier live baseline covers the same Atlas explanation. |
| Summit | The deterministic view attributed the missing benchmark to too few eligible peers, exposed no peer count, and served a manual scenario with no remaining peer gap. A targeted check verified the renamed gap label. |
| Mobile assistant | The first capture ran during chart resize and measured overflow before layout settled. A targeted rerun waited for final layout and captured a 390 px viewport with no horizontal overflow and a visible composer. |
| Developer view | Requests without the token returned HTTP 401. The authenticated browser showed the matching runtime requests, failures within correction stages, tool outcomes and memory operations, with no prompt text. |

The final runtime snapshot contained **7 AI requests** and **19 provider attempts**, all with reported usage. Two AI requests released explanations, four released supported limitations, and one produced a memory proposal. The explicit confirmation was a separate zero-provider request. Initial validation passed **6/7**. Corrections were attempted on **2/7**, and both recovered an accepted answer. **P50 was 11.14 s** and **P95 was 22.68 s**, including memory extraction in the runtime AI sample. The slowest request was the reviewed Meridian correction at 26.64 s.

OpenAI reported **53,088 input tokens**, including **17,605 cached**, and **5,561 output tokens**. The budgeted provider and PostgreSQL traces both recorded **$0.12833650** estimated spend. Estimated cost per completed, fully priced request was **$0.01833**. Estimates omit unreported cache-write charges.

The final browser sample contained no withheld or technical-failure response. Separate offline tests injected invalid responses and provider failures into the real app, then verified the withheld and technical-failure trace categories. Those controlled traces are excluded from the browser runtime capture. The normal database had zero verification memory facts, proposals, and traces after shutdown. The disposable evaluation schema was removed.
