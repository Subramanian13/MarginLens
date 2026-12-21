# Runtime observability

MarginLens records one sanitised row for each application-level explanation, investigation, memory extraction, or memory mutation when observability is enabled. A request and its provider calls measure different things. A request can use zero provider calls, one generation attempt, or a sequence of generation, review, and correction attempts. Malformed HTTP bodies rejected before reaching the application are outside the dataset. Standalone offline evaluations and their mocked providers do not write runtime traces.

## Access and lifecycle

The backend requires both `OBSERVABILITY_ENABLED=true` and a valid dedicated bearer token of at least 32 characters. The separate `/developer` page is opt-in and keeps the supplied token in browser memory. Its API responses carry `Cache-Control: no-store`. The browser build receives the enablement flag only. This local shared-token setup provides no individual identity, tenant-level developer roles, access audit trail, or production authentication. Keep this prototype on loopback.

Revision `0003` creates the trace table. The existing AI harness supplies validation results, timing, tool outcomes, provider attempts and reported token counts. The application records explicit memory outcomes independently of provider activity. The background writer uses its own transaction. A trace write failure logs only the error class and leaves the customer response intact. A process crash or database outage can lose a trace. The dashboard is operational visibility rather than a complete audit log.

Trace rows contain synthetic identifiers, configured models, final classifications, timings, known tool names, fixed diagnostic categories and reported usage. Prompts, response prose, reasoning, private evidence, tool arguments, raw logs, financial documents, and secrets stay outside the table. Statement IDs are recorded only when ownership is verified. Rows remain in PostgreSQL until pruned. The dashboard queries up to 30 days and caps its scope at the latest 5,000 matching rows, with a visible truncation message. The recent table displays up to 50 entries.

The explicit prune command previews the number of rows older than 30 days. Add `--apply` to remove them. It touches request traces only.

```sh
docker compose exec -T backend .venv/bin/python -m app.observability.prune
docker compose exec -T backend .venv/bin/python -m app.observability.prune --apply
```

A production implementation would need a least-privilege database role, audited identity and access, transport security, a scheduled retention policy, and explicit rules for linking reports to customers. Cost estimates use reported usage and known Standard prices. They omit unreported usage and cache-write adjustments.

## Metrics

| Metric | Definition |
| --- | --- |
| AI requests | Count of overview, expense, investigation and memory extraction requests in the selected filters. Confirmation, rejection, correction and withdrawal stay in the memory section. |
| Provider calls | Number of attempted provider invocations across those requests, including generation retries, review, and corrective generation. Usage reports count the attempts with token data. |
| Outcomes | Released explanations, supported limitations, refusals, withheld candidates, technical failures, and completed memory operations have distinct categories. A runtime refusal describes the returned status. Its correctness is assessed separately in evaluation. |
| Initial validation pass rate | Initial schema and deterministic passes divided by requests whose initial candidate was evaluated. Technical failures before validation are excluded from this denominator. |
| Correction rate and recovery | Corrections attempted divided by all AI requests. Recovery counts an accepted explanation or supported limitation divided by correction attempts. |
| Review | Final review status per request. Expanded stages show each attempted verdict, including a failure followed by a pass. |
| P50 and P95 | Linearly interpolated request times for filtered AI requests. Failed and withheld requests are included. Generation time includes tool execution, which is also shown separately. |
| Tokens and estimates | Sums use reported values. An empty or unreported measure is shown as unavailable. Average completion cost divides fully priced completed requests’ cost by their count. The coverage count shows completed requests with full pricing. |
| Tools and memory | Counts by allowed tool and outcome, including valid unavailability, rejected arguments, execution failure, and reuse. Memory shows operation outcomes and each inspected request shows its affected item count. |

Check the [evaluation report](AI_EVALUATION.md) for offline correctness metrics and controlled reviewer examples. Runtime metrics describe what this application did within the selected time window.
