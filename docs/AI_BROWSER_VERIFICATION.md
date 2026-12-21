# Milestone 6.9 live browser verification

Headless Chrome 159.0.8154.110 exercised the dashboard against the actual FastAPI backend, synthetic PostgreSQL fixture and GPT-6.2 Sol generation and review. The test used the normal disabled workspace separately to verify deterministic availability and keyboard behaviour. The synthetic browser responses and server timings are recorded in the [structured capture](AI_BROWSER_VERIFICATION.json).

| Browser check | Observed result |
| --- | --- |
| Meridian overview | Automatic explanation reported a 5.00% EBITDA margin and a 6.10 percentage-point gap below the peer mean. |
| Meridian staff expense | The explicit explanation compared 35.00% with the 30.86% peer ratio. The first test selected a hidden duplicate evidence label. A targeted retry verified the visible disclosure and captured it. |
| Meridian staff investigation | The assistant separated the +4.14 pp accounting difference from possible causes and identified missing staffing information. |
| Meridian 10% fuel scenario | The first request carried the previous staff category and was withheld after correction also lacked required assumptions. The general assistant now clears that category when leaving Expenses. A fresh browser retry included all assumptions, returned £144,000 hypothetical EBITDA and a 7.20% margin, and reopened the deterministic simulator with fuel set to 10%. |
| Proposal and confirmation | The model proposed partial driver outsourcing from 1 October 2025. No confirmed entry appeared before the selected proposal was saved. |
| Confirmed context follow-up | The assistant labelled partial outsourcing as confirmed customer context and the earlier direct-employment record as synthetic and unconfirmed. It attributed no cause to the profitability gap. |
| Improvement investigation | The response suggested reconciling payroll and outsourced-driver invoices and checking fuel consumption and ledger composition before taking action. It produced no conditional cost-cutting recommendation. |
| Atlas overview | The model described an above-benchmark margin and explained how lower fuel and maintenance ratios offset some higher ratios. |
| Oakfield overview | The model retained the margin comparison and identified missing P&L and unavailable expense attribution. |
| Summit overview and simulator | The model attributed the unavailable benchmark to too few eligible peers and retained the customer's 14.00% margin. The deterministic manual simulator remained available with no peer gap. |
| Scenario switch | The browser switched to Atlas during a Meridian investigation. Atlas's assistant contained no Meridian question or response. |
| AI disabled and keyboard access | Financial metrics stayed visible. Enter opened and focused the assistant, and Escape closed it and restored focus. The mobile drawer and overview, and the tablet simulator, were checked in Chrome. |

Across both browser passes, **34 Responses API requests** used **100,914 input tokens**, including **26,011 cached**, and **9,357 output tokens**. Estimated usage cost was **$0.2459771** against the **$2** budget. The median browser AI response was **11.606 s** and the maximum was **16.550 s**. Median and maximum cover browser-visible AI generation responses and exclude memory extraction and the request whose browser scope was switched. Cost includes review, correction, extraction, and the server work that finished after the customer switched scopes. It uses standard reported token prices and excludes unreported cache-write charges. No browser JavaScript errors were recorded.

After shutdown, local PostgreSQL contained zero verification schemas, zero demo customer-reported facts, and zero demo proposals. The [screenshot gallery](IMPLEMENTATION_STATUS.md#milestone-69) contains real browser captures. The regular dashboard remains the deterministic prototype. The demo scope, one browser engine, and this set of synthetic questions limit what these checks establish.
