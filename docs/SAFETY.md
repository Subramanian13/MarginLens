# Safety and limitations

MarginLens is a loopback-only prototype for synthetic companies. The demo allowlist and statement ownership checks constrain each request to an approved company and accounting period. Private peer records are excluded from customer responses and AI tools. These controls are scoped to the demo and do not provide a production identity or authorisation system.

## What the application can evidence

- Financial comparisons and hypothetical calculations come from deterministic services. The AI selects eligible evidence and explains it. An expense contribution reconciles the reported margin gap under the accounting assumptions. Establishing its operational cause requires further evidence.
- Missing detailed P&L can block attribution even when a margin benchmark is possible. Too few comparable peers can block benchmarking while leaving a manual scenario available using the customer’s reported amounts.
- The simulator holds turnover and other expenses constant and excludes implementation costs and indirect effects. The figures are hypothetical and carry no guarantee of achievable savings.
- Business-context entries are synthetic or customer-reported. AI extraction stages typed proposals for explicit customer approval. The selected period and provenance govern retrieval. Customer confirmation establishes who reported a detail, with independent verification still required for causal claims.

## How AI answers are checked

The server manages scope, allowed tools, and evidence references. The harness treats user questions and previous turns as untrusted input and bounds its provider calls. Responses use structured output. The validator checks evidence ownership, accounting period, eligibility, signed figures and units. Free-form financial analysis goes through a separate semantic review. The application can withhold an answer if validation fails or required review is unavailable. Telemetry excludes prompt text, response prose and financial evidence. [Architecture](ARCHITECTURE.md) · [Observability](OBSERVABILITY.md)

The [evaluation](AI_EVALUATION.md) records invalid and withheld answers as well as successes. The tests are synthetic and limited in coverage. Semantic review can miss a misleading claim, and numerical checks alone cannot interpret all prose. The prototype’s minimum peer count is one release control and does not rule out re-identification or inference across multiple queries.

## Before a production deployment

A production release would need authenticated tenant isolation, audited roles and consent, input and accounting reconciliation on representative data, documented data usage and retention, and privacy testing of aggregate releases. Broader evaluation would need independent reviewers, repeated model checks, tests on varied accounting practices and operating conditions, and operational escalation and recovery plans.
