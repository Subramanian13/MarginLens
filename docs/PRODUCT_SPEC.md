# Product specification

MarginLens helps SME customers compare their EBITDA margin with comparable businesses, understand how expense categories contribute to the difference, investigate potential improvement opportunities, and explore hypothetical financial changes. Its scope is profitability intelligence. Customers retain responsibility for business decisions.

The prototype will use clearly identified synthetic company-level financial data. The original assignment dataset is reserved for separate feasibility analysis.

The scope below describes the completed assessment prototype. The [implementation history](IMPLEMENTATION_STATUS.md) records how the milestones were delivered.

## Benchmarking, attribution and simulations

Each demo statement has one primary benchmark when the data supports it. A reliable complete-P&L cohort can explain the signed EBITDA margin gap by expense category. A margin-only benchmark supports comparison without expense attribution. Customers with insufficient peer data retain their own valid metrics.

Meridian adds a below-benchmark demonstration with complete expense detail while keeping the reference population stable. Atlas demonstrates that negative net gaps and offsetting expense contributions can be shown, Oakfield demonstrates margin comparison with no expense detail, and Summit demonstrates manual simulation when a personalised benchmark is unavailable.

Manual what-if and benchmark-reference scenarios recompute EBITDA with hypothetical expense adjustments. The API permits 0–100% manual inputs. The dashboard exposes a 0–30% slider range. A benchmark-reference scenario uses the peer ratio as a calculation input, and its output does not establish an optimal or achievable target.

## Customer dashboard

The demo opens on Meridian's profitability overview. A separate prototype selector switches companies and keeps the selected accounting period consistent across pages. The four customer pages progress from financial results and peer context to expense detail, hypothetical what-if controls and customer-managed business context.

Meridian and Atlas expose complete attribution and appropriate simulation options. Oakfield retains a margin comparison with expense detail marked unavailable. Summit keeps its own financial metrics and manual simulator while peer results are withheld. Capability states follow the backend response.

The dashboard presents the deterministic financial record first, with methodology and detailed comparisons available on demand. The current experience uses interface labels, factual status messages and definitions. Contextual AI explanations accompany the deterministic views.

## AI explanation service

The backend supports direct explanations of the selected overview and expense category. An exploratory question can retrieve approved scoped evidence and run a hypothetical simulation. Explanations separate verified observations, unverified hypotheses, proposed investigations or conditional changes, and limitations.

The service preserves the deterministic financial decisions shown in the dashboard. Missing P&L prevents expense attribution and insufficient peers prevent personalised benchmark claims. Simulations remain hypothetical. The existing dashboard offers deterministic functionality independently of this backend AI interface.

## Business memory

Customers can review structured business context and decide which extracted facts to confirm. Confirmation records what the customer reported and does not independently verify the information or explain financial outcomes. Fields can remain unknown and the system can ask for clarification.

A real operating change and a correction have different effects in historical analysis. A change can give a reporting period two relevant versions. A correction preserves the original report for review and removes it from active analysis. Withdrawal keeps the history while removing the fact from use. Customers review and apply proposals through Business profile & data.

## Evidence and evaluation

The AI backend distinguishes reported financials, aggregate comparisons, accounting contributions, self-reported operating facts, and hypothetical outcomes. Explanations cite scoped evidence and identify acquisition of additional information as investigation. Conditional suggestions have explicit conditions. If an explanation cannot pass evidence validation and required review, the API reports that it could not provide the explanation and the deterministic dashboard remains operational.

The synthetic evaluation measures both initial and final response quality against financial facts, access restrictions, expected decisions, and independent reviewer labels. It includes the previously observed expense evidence, sensitivity, signed contribution, and unavailable benchmark errors.

## Customer-facing AI

The overview automatically shows a validated profitability insight when the service is available. Each eligible expense detail offers a direct explanation and an investigation entry point. Improvement opportunities supports a customer-triggered investigation, with verified observations, unverified possibilities, suggested checks and conditional actions shown separately. Hypothetical results can open the existing calculators with eligible inputs.

The shared assistant follows the selected company and statement across the four pages. Customers can inspect the financial or operational evidence behind an observation and continue with a follow-up. Business profile & data records business updates only after explicit confirmation and keeps the original history when a fact is corrected or withdrawn. A relevant change gives the customer the option to refresh prior explanations.

## Final prototype experience

The overview pairs its concise insight with the deterministic margin comparison and keeps expense drivers close. Expense details prioritise the business ratio, peer average, and impact on the margin difference. Expanded views preserve methodology, sensitivity, provenance, and evidence. The improvement page presents supported investigations and conditional actions alongside the deterministic simulators. Hypothetical outputs show the current and scenario values and the change under explicit assumptions.

Business profile separates period-relevant facts from current facts. Confirmed changes clear outdated assistant responses and offer a fresh investigation. The internal developer view is absent from customer navigation and uses a separate access token.
