# Decision log

## Financial outputs and AI

- All financial calculations are deterministic.
- All natural-language financial explanations are LLM-generated.
- The LLM must use supplied financial figures and benchmarks and must never invent them.
- Financial eligibility decisions follow deterministic rules and cannot be overridden by the LLM.
- Individual peer financial records must never be exposed to customers or the LLM.
- Unsupported recommendations must be withheld.
- Hypothetical simulations must be identified as hypothetical and must never be presented as achievable savings.
- Deterministic functionality must remain available when the LLM is unavailable.
- Future AI implementation will use one agent with controlled tools and bounded execution.
- Business memory will use structured, versioned records with customer confirmation.

## Data and delivery

- Clearly distinguish synthetic prototype data from original assignment data. Reserve the original assignment dataset for separate feasibility analysis.
- Implement one milestone at a time and obtain approval before proceeding.
- Use separate liveness and readiness endpoints so an API response and a successful database query can be verified independently.
- Use the official PostgreSQL image and a named volume for local database persistence.

## Milestone 6.2

- Store money in Decimal and NUMERIC and derive EBITDA margin from reported EBITDA and positive turnover.
- Treat expense rows with zero amounts as explicitly reported. Preserve unavailable breakdowns as missing, and enforce reconciliation only for complete statements.
- Generate EBITDA from turnover and a target margin, then allocate derived expenses in pennies to keep financial totals consistent.
- Maintain stable SIC and taxonomy identifiers. The demo coverage bands verify the fixture population and establish no future selection policy.
- Keep cash flow, financing, tax and capital items outside the simplified operating expense taxonomy.
- Use stable synthetic identifiers and an artifact checksum. Reject conflicting seeds transactionally and preserve existing rows.
- Keep financial data access internal and expose the three synthetic demos through the local inspection command. Seed business context as unconfirmed and preserve versions by effective date.

## Milestone 6.3

- Use deterministic relative turnover distance with exact SIC and period filters. The policy uses all qualifying peers in the selected band, so a KNN library would add no capability.
- Use type-7 quartiles and retain flagged values in primary cohort statistics. Use outlier-excluded statistics only for sensitivity.
- Require the reduced diagnostic sample to meet the same minimum as the original. For a zero IQR, keep the strict fence rule.
- Qualify a moderately sensitive mean. Fall back to the original median only when its sensitivity is acceptable, and withhold the benchmark if the applicable check fails.
- Keep customer-facing aggregate responses separate from internal cohort diagnostics. Apply a minimum of 20 peers on the API even when the developer CLI's policy uses a smaller sample.
- Determine preliminary P&L comparability from explicit synthetic applicability and preserved reported amounts. Future expense calculations need their own same-cohort EBITDA and category statistics.

## Milestone 6.4

- Keep Meridian's fixture and seed separate from the original 500-company generator and manifest. Use explicit provenance and supplementary IDs for peer isolation, independent of demo access.
- Use one reliable complete-P&L cohort for the EBITDA mean and every expense ratio. Expand that cohort only for insufficient preferred-band count, then fall back to margin-only when statistical or reconciliation checks fail.
- Treat the synthetic SIC expense mapping as exhaustive for the declared synthetic sources. Preserve observed zero, verified non-applicability and missing data as separate states. The existing source and taxonomy fields suffice for this controlled dataset.
- Use exact ratio arithmetic and a zero reconciliation tolerance. Round ratios and currency for display, with waterfall steps computed from neighbouring rounded balances.
- Run simulations against observed expenses with penny rounding and structured hypothetical assumptions. A matching peer ratio supplies a reference scenario. Monetary gap equivalents express ratio differences at customer turnover.

## Milestone 6.5

- Use a dashboard-first experience. Financial facts and data availability are immediately inspectable, and customers can drill into expense ratios or test a hypothetical change without a conversational step.
- Keep the synthetic scenario selector separate from primary navigation. Use a statement-scoped workspace and abort stale requests when selections change.
- Use the backend's capability, unified benchmark and waterfall balances. Keep numeric conversions on the frontend to formatting, chart coordinates and converting percentage inputs to API ratios.
- Provide observed, unavailable and non-applicable data labels and use signs and text along with colour. Offer a waterfall table for keyboard and screen-reader access.
- Extend the API with allowlisted read-only scenario and statement profile data. Reserve personalised explanations, recommendations and context editing for later milestones.

## Milestone 6.6

- Use the OpenAI Responses API with AsyncOpenAI, Pydantic-derived strict schemas and a custom bounded loop for explorations. Direct explanations receive preselected context and no function tools.
- Resolve customer ownership, statement and capability before each paid model call sequence. Keep provider-visible evidence synthetic and scoped, and reuse the deterministic benchmark and simulation decisions.
- Replay function calls and their outputs in memory with stateless requests. Limit rounds, calls, output and total request time, with at most one bounded retry for transient failures.
- Fail closed on invalid structured observations and keep semantic review as a later milestone. Preserve the deterministic endpoints when AI is disabled or unavailable.
- Separate routine mocked tests from the explicit paid verification run. Record provider usage and cost estimates only for reported tokens.

## Milestone 6.7

- Use PostgreSQL structured values and the existing context table so provenance, owner and effective dates remain explicit.
- Hold extracted candidates in a separate proposal table. Require application-level confirmation and serialize mutations per company. Expire pending proposals after seven days.
- Preserve undated reports independently from statement-period facts. Use a closing date for genuine changes and an inactive predecessor for corrections and withdrawals.
- Restrict persisted values to a registry of counts, percentages and categorical codes. Pass only date-relevant, revalidated context to the agent and keep its tool read-only.

## Milestone 6.8

- Evidence remains request-local. Synthetic verification captures have enough released evidence to reproduce comparisons and review decisions without a PostgreSQL evidence migration or a permanent store of customer prompts.
- Only the exact canonical rendering of one reported customer fact bypasses semantic review when there are no qualifying sections and benchmark and attribution eligibility are present.
- One fixed, tool-free reviewer classifies material interpretation failures. A separate correction can use only the existing evidence. Permissions and reviewer availability fail closed.
- The comparison keeps the existing generation default and uses both approved account-verified models at low reasoning effort. The reviewer stays fixed and paid calls share a $5 estimated budget.

## Milestone 6.9

- Keep the four-page financial dashboard and layer validated explanations alongside its existing figures, charts and calculators.
- Defer one automatic overview per loaded workspace until availability is known. Use explicit requests for expense detail, investigations, simulator explanations and memory extraction.
- Keep recent conversation context in statement-scoped browser state. It can clarify a question and cannot establish financial evidence or permissions.
- Refresh explanations manually after period-relevant context changes. Proposal and fact edits require explicit application requests.
- Use a native responsive assistant dialog and progressive evidence disclosure. Verify live against a disposable synthetic schema with a $2 cost limit.

## Milestone 6.10

- Keep observability in PostgreSQL and project only existing request telemetry plus allowed tool outcomes and memory results.
- Store one row per application request. Count provider attempts separately and publish the coverage for estimates and validation rates.
- Require explicit configuration for the internal route and a long, dedicated backend token. Retain request scopes only from authorised synthetic records.
- Refine the existing pages without changing financial calculations. Use expandable evidence and discard assistant turns when confirmed context changes.
- Provide an explicit Compose configuration for local AI and the developer view. Keep runtime deployment and final submission outside this milestone.
