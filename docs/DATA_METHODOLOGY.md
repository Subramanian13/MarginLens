# Data methodology

The application dataset consists entirely of fictional company identities and synthetic financial records. The original Allica assignment dataset is reserved for separate feasibility analysis. The ranges, frequencies and expense weights below are illustrative design assumptions. They do not represent measured industry statistics or conclusions from the assignment data.

## Accounting and validation

Synthetic statements use simplified GBP accrual accounting. For a complete P&L, turnover less operating expenses equals reported EBITDA to the penny. Operating expenses exclude interest, income tax, depreciation, amortisation, financing flows and capital expenditure. Real-world EBITDA reconciliation can require other operating income, accounting adjustments and more detailed mappings.

Money uses Python Decimal and PostgreSQL NUMERIC(18,2). The derived EBITDA margin is EBITDA divided by positive turnover. Zero turnover leaves the ratio undefined, and a valid negative EBITDA yields a negative margin. Losses, zero turnover and EBITDA exceeding turnover are observations for inspection. Data-layer validation retains legitimate unusual values. Benchmarking applies separate statistical diagnostics.

An explicit zero is an expense line with amount `0.00`. A missing line has no amount, and categories outside an industry's expense set can be inapplicable. A statement marked complete must include the applicable synthetic industry categories and reconcile. In this dataset, a statement marked as having no detailed P&L has no expense lines and can still have a defined EBITDA margin.

Validation rejects malformed identifiers, invalid periods, unsupported currency or basis, non-finite or invalid-precision money, broken references, duplicate statements or category lines, and incomplete or unreconciled records labelled as complete. Separate reporting tracks missing detail and unusual values without treating them as invalid.

## Expense taxonomy

| Stable ID | Display name |
| --- | --- |
| `staff` | Staff costs |
| `contractors` | Contractor and subcontractor costs |
| `fuel` | Fuel |
| `maintenance` | Vehicle and equipment maintenance |
| `materials` | Materials and supplies |
| `utilities` | Energy and utilities |
| `premises` | Premises |
| `insurance` | Insurance |
| `other` | Other operating expenses |

## Generation

Dataset version **6.2.0** defaults to seed **620**. A seeded Python random generator draws company sizes and annual turnover. Each non-demo company has two April-to-March financial periods ending in 2025 and 2026. Each demo has the 2025-04-01 to 2026-03-31 statement. The generator draws target margins from a triangular distribution with illustrative minimum −18%, mode 11.5% and maximum 34%. A designated freight case has £45 million turnover and a −65% margin for sensitivity exercises.

The generated EBITDA is rounded to pennies before subtracting it from turnover to derive the operating expense total. Per-industry category weights receive independent variation and the total is allocated in integer pennies. The largest fractional remainders receive any residual pennies, with stable category-ID tie-breaking. Most statements include detail. A subset omits it entirely, and a few complete records include explicit zero lines. Synthetic business context is sparse, versioned with inclusive effective dates, and unconfirmed.

| SIC | Industry | Companies |
| --- | --- | ---: |
| 49410 | Freight transport by road | 180 |
| 49420 | Removal services | 70 |
| 49320 | Taxi operation | 50 |
| 41202 | Construction of domestic buildings | 100 |
| 43210 | Electrical installation | 96 |
| 43991 | Scaffold erection | 4 |

Generation reserves 40 complete other companies per Profile A and B coverage band. In the default dataset, 75 other complete companies share Atlas's exact SIC and period with turnover of £1–3 million. For Oakfield, 61 other complete companies share its exact SIC and period with turnover of £1.5–4.5 million. These coverage checks do not select peers for benchmarks.

## Demo scenarios

| Profile | SIC | Turnover | EBITDA | Derived margin | Expense detail |
| --- | --- | ---: | ---: | ---: | --- |
| SME-001 Atlas Transport Ltd | 49410 | £2,000,000 | £240,000 | 12% | Six categories totalling £1,760,000 |
| SME-002 Oakfield Construction Ltd | 41202 | £3,000,000 | £300,000 | 10% | Unavailable |
| SME-003 Summit Scaffolding Ltd | 43991 | £800,000 | £112,000 | 14% | Eight categories totalling £688,000 |
| SME-004 Meridian Transport Ltd | 49410 | £2,000,000 | £100,000 | 5% | Six categories totalling £1,900,000 |

Atlas has 25 employees. Its unconfirmed synthetic context describes a 20-vehicle fleet, owned vehicles, directly employed drivers, and unknown fuel procurement. Oakfield exercises valid margin with unavailable expenses. Summit exercises exact-SIC sparsity with only three other companies in its classification.

Meridian has 28 employees and unconfirmed context describing an owned 22-vehicle fleet, directly employed drivers, and unknown fuel procurement. The application contains **500 original reference companies plus this supplementary demo**. Meridian is reproducibly seeded with separate provenance and kept outside every reference peer population. The original generator, manifest and checksum are preserved. The existing provenance field and synthetic taxonomy suffice, so this milestone requires no metadata migration.

The manifest records counts, completeness, assumptions, and a SHA-256 checksum computed from canonical JSON for the dataset payload. See the [default manifest](../data/synthetic-manifest.json) and the [generation and inspection commands](DEVELOPMENT.md#generate-and-seed-the-financial-dataset).

## Benchmark methodology

The prototype matches exact five-digit SIC strings, exact start and end dates, GBP and accrual basis. It excludes the customer, incompatible or invalid statements, zero turnover, and ambiguous duplicate period statements. Each eligible peer company contributes once. Negative EBITDA and a valid statement without detailed P&L remain eligible.

Relative turnover distance is the absolute turnover difference divided by customer turnover. The engine includes the boundary and uses every eligible peer within 25% if at least 20 qualify. Otherwise it checks the 50% band. There is no cross-SIC fallback. Ties sort by company and statement identifiers. A direct distance calculation is sufficient because matching uses one numerical dimension, hard filters, and all peers inside a specified band.

| Policy setting | Default |
| --- | ---: |
| Preferred turnover tolerance | 25% |
| Expanded turnover tolerance | 50% |
| Minimum peers | 20 |
| IQR fence multiplier | 1.5 |
| Low mean sensitivity | Up to 1 percentage point |
| Moderate mean sensitivity | Above 1 and up to 3 percentage points |
| High mean sensitivity | Above 3 percentage points |
| Maximum median sensitivity for fallback | 1 percentage point |

Quartiles use type-7 linear interpolation at position `(n - 1) × p` in zero-indexed sorted margins. The IQR is Q3 less Q1. Values strictly outside Q1 minus 1.5 IQR or Q3 plus 1.5 IQR are flagged. With zero IQR, both fences coincide. A constant cohort flags nothing, and a value differing from that common fence is flagged. Flagged observations stay in the original mean and median. [R sample quantiles](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/quantile.html), [NIST box plot fences](https://www.itl.nist.gov/div898/handbook/prc/section1/prc16.htm)

Sensitivity is the absolute change between the original and outlier-excluded statistic, in percentage points. The reduced cohort must still meet the configured minimum. The original arithmetic mean is available for low or moderate mean sensitivity, with an explicit qualification for moderate sensitivity. With high sensitivity, the original median is available only if its change is within the configured tolerance. Otherwise the benchmark is withheld. The revenue-weighted margin divides summed EBITDA by summed turnover and is an internal comparison.

Money stays in Decimal. Ratio arithmetic, interpolation, and threshold comparisons use exact rational numbers. Margins and quartiles are rounded to eight fractional decimal places for output, and sensitivity is rounded to six decimal places in percentage points. For example, a margin change from 0.10 to 0.11 is 1 percentage point.

The minimum count, eligibility checks and sensitivity rules are illustrative prototype checks. A sample of 20 can still be biased by industry coverage or by how financial records were collected. Aggregate releases can also be combined with other releases or outside knowledge, so the count alone cannot guarantee anonymity. The demo API suppresses peer counts and cohort statistics when a benchmark is withheld and releases no peer identities, records, outlier-filtered statistics or internal diagnostics.

### Expense category comparability

Within this synthetic dataset, the configured industry taxonomy identifies applicable categories. A recorded `0.00` is an explicit zero. An absent applicable line is missing, even when all other rows reconcile. An absent category outside the explicit synthetic SIC mapping is treated as inapplicable for this dataset. A reported line outside its SIC mapping makes the statement incomparable for expense benchmarking, and an unknown applicability mapping prevents a statement from being marked comparable.

The current schema cannot store a per-statement assertion that an absent category is missing or verified inapplicable. Before using data whose applicability varies by company or period, add an explicit statement/category applicability status and, if needed, its source. Preserve reported amounts separately and avoid backfilling missing amounts with zero.

For these declared synthetic sources, the SIC mapping defines an exhaustive operating expense taxonomy. Verified non-applicable categories contribute zero to the additive calculation. Missing required lines and unknown applicability block a complete breakdown. For Meridian, contractor costs, materials and utilities are verified non-applicable. SIC alone does not establish category applicability for real companies.

## Unified profitability attribution

For a customer with comparable complete P&L, the engine selects the 25% turnover band if it contains enough comparable complete-P&L peers, otherwise it checks 50%. It applies the same IQR and mean-sensitivity policy to EBITDA and every required expense category. High sensitivity, an undersized diagnostic sample or failed reconciliation withholds the entire breakdown. A sufficient preferred band is never broadened for statistical reliability. Margin-only fallback uses the existing mean, median or unavailable policy. A median has no additive expense attribution.

For every category, the customer ratio is expense divided by customer turnover. The peer ratio is the arithmetic mean of each peer's expense divided by its own turnover, using the exact cohort that supplies the EBITDA mean. The signed contribution is customer ratio minus peer ratio. Relative difference divides the customer ratio by the peer ratio and subtracts one. A zero peer denominator yields null. Monetary equivalent multiplies the signed contribution by customer turnover.

The net gap is peer EBITDA margin minus customer EBITDA margin. Positive and negative expense contributions sum to that gap under the simplified accounting model. The reconciliation tolerance is zero because the ratio calculations use exact fractions of Decimal amounts. A nonzero residual withholds the additive result. For display, waterfall deltas are differences between adjacent rounded cumulative balances. This preserves the displayed start and end margins and can shift a step by one display unit. Monetary equivalents are comparisons at customer turnover and do not establish achievable savings.

## Hypothetical simulations

A manual scenario applies each finite 0–100% adjustment to an observed expense amount on a verified complete customer P&L. Reduced amounts stay non-negative. An observed zero can be used, while an unobserved category cannot be adjusted. Manual scenarios are available without a peer benchmark. For a benchmark-reference scenario with full attribution, an above-peer expense can be reduced to the corresponding cohort mean ratio at customer turnover. Equal or below-peer expenses produce an unavailable scenario.

Each category reduction is rounded to GBP pennies using half-even rounding before totaling. Hypothetical EBITDA equals reported EBITDA plus those rounded reductions. Margin is derived at unchanged turnover. The signed remaining gap equals the available peer margin minus the hypothetical margin. Other expenses remain unchanged. Implementation costs and indirect financial or operational effects are excluded. Results are hypothetical and provide no forecast or guarantee of achievable savings.
