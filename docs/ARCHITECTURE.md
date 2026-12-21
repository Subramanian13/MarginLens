# Architecture

The React TypeScript frontend uses Vite, Tailwind CSS, shadcn/ui, and Recharts. Vitest covers the application shell. The browser calls the FastAPI service directly using a configurable API base URL. The API allows configured browser origins.

FastAPI uses Pydantic for validation and environment configuration. SQLAlchemy manages PostgreSQL connections and request-scoped sessions. Alembic owns schema migrations. Pytest covers backend behavior. Docker Compose starts both applications and PostgreSQL with a named data volume.

`GET /health` reports API liveness independently of PostgreSQL. `GET /ready` executes `SELECT 1` and returns HTTP 503 when PostgreSQL cannot serve the query. The local smoke script checks both endpoints and verifies browser-origin access. Application events are logged as JSON.

The deterministic backend uses Decimal amounts and exact rational calculations for financial comparisons. The optional LLM integration uses the OpenAI Python SDK and a custom, bounded tool harness. See [the decision log](DECISION_LOG.md) for the financial and AI boundaries.

## Financial data layer

Companies own financial statements and effective-dated business context versions. A statement has at most one expense line per taxonomy category, and a category can be shared by many statements. PostgreSQL enforces foreign keys, the unique company-and-period key, the statement-and-category key, and the active context company/key/start-date key.

Pydantic checks record structure before deterministic cross-record validation. The financial repository supports exact-period statements, expense details, and inclusive context overlaps. Context queries return all versions overlapping the requested period, newest first within each key. The demo service checks an explicit synthetic allowlist and source markers. The demo allowlist is a prototype access boundary and provides no production banking authentication.

The CLI generates, verifies, seeds and inspects the dataset. A seed uses a PostgreSQL transaction and compares rows on primary-key conflicts before proceeding. The database retains existing data, and mismatches abort the seed. [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html)

## Benchmarking engine

The benchmarking repository fetches synthetic companies by SIC, matching-period statements and grouped expense rows. The engine validates candidate statements, selects the turnover band, and evaluates statistics and sensitivity. The complete-P&L policy evaluates a single comparable cohort for the primary EBITDA mean and every expense ratio.

The benchmark service looks up a statement owned by one of the four allowlisted synthetic demos. The FastAPI route returns only the typed aggregate response. The local CLI can also display stage counts, exclusions, and preferred, expanded and selected band diagnostics. Neither interface exposes peer rows. A missing benchmark for a valid request is returned as structured HTTP 200 data.

## Attribution and simulation

The financial seed command adds Meridian separately with `synthetic_demo_supplement` provenance. The demo access map accepts that source for SME-004. The peer repository accepts only the original reference sources and excludes supplementary IDs. The same eligibility rules apply in the cohort evaluator, which keeps the original demo companies eligible as reference peers for other businesses.

The unified service tests the selected complete-P&L band's EBITDA mean and all category ratios for reliability, then reconciles the additive breakdown. If this path is unavailable, the existing margin-only selection runs on its own eligible population. The public benchmark, attribution and expense endpoints share that decision. The inspection CLI can show the separate candidate cohorts and expense diagnostics, without peer rows.

The simulations derive expenses and EBITDA from the selected demo statement in memory. Benchmark-reference simulations use exact aggregate ratios from the unified attribution. The result carries structured assumptions and the persistence layer has no simulation write path.

## Customer frontend

`App.tsx` maintains the selected demo company, period and hash-based navigation. The statement workspace is keyed by company and statement and loads the profile and attribution together. The attribution response supplies the unified benchmark on all four pages. Expense filters and sorting are requested from the server. The resource hook aborts outdated requests, scopes results to their request key, and retains data during a same-selection refresh.

The typed client uses the demo catalog and statement profile endpoints to populate selections and read-only context. Those routes reuse the demo allowlist, statement ownership and synthetic provenance checks. The existing attribution, expense and simulation endpoints provide the outputs. The backend also provides the signed margin gap and whether manual simulation is eligible.

The pages render from the backend capability state and nullable fields. Financial formatters convert decimal ratios to percentages or percentage points for display. Recharts plots ranges from the supplied waterfall balances and the page offers a semantic table with the same steps. The chart module loads on demand. Responsive styles put navigation above the content on narrower screens and stack the expense table into labelled rows on mobile.

Expense details place contextual explanations below the verified comparison. The improvement view can transfer supported scenarios into the deterministic calculators.

## AI execution

The backend's `app.ai` package exposes direct overview and category explanations and a bounded exploratory workflow. `context.py` resolves demo and statement ownership with a scoped SQLAlchemy session, then builds a request-local snapshot of deterministic results. The immutable scope holds the request ID, period, interaction and capability. Provider requests carry synthetic financial evidence and period metadata, while API scope remains server-owned.

`tools.py` defines nine functions with Pydantic arguments and a validated evidence result shape. The functions cover financial summary, peer benchmark, expense breakdown, expense details, business context, manual and benchmark-reference simulation, methodology and data limitations. The two expense views omit comparative detail when attribution is unavailable. The benchmark tool exposes only eligible aggregates. Simulation uses the existing manual scenario engine, and the agent reads business context without writing it. Each version identifies its source and confirmation status.

`provider.py` uses the official asynchronous SDK with strict structured output, function tools and `store=false`. The harness replays function calls, associated results and opaque encrypted reasoning items in memory. It submits neither a stored response ID nor a persistent conversation. [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling), [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [stateless reasoning](https://developers.openai.com/api/docs/guides/reasoning)

`harness.py` limits the entire request, tool rounds, attempted tool calls and output tokens. Independent calls use the in-memory snapshot concurrently without sharing a SQLAlchemy session. The harness reuses identical tool results per request and sends each result with its original function call ID. It records structured operational counters and failure reasons through the existing JSON logger. Full model output, tool arguments and synthetic evidence are collected only by explicit development verification.

`validation.py` checks scoped evidence references, exact structured values and units, capability eligibility, simulation assumptions and allowed action types. Unsupported structured output is withheld. This baseline cannot establish the semantic correctness of free-form prose, causality or the appropriateness of an operational recommendation. The evidence registry and the semantic review workflow are described below.


## Business memory

Alembic revision `0002` extends `business_context` with state, revision kind, a supersession link and an optional closing date. Authoritative accounting data stays in its own tables. Existing seed rows keep their stored values and dates. A new `business_context_proposals` table holds only validated candidates, an opaque source message reference, owner and optional statement scope, expiry and decision metadata. The application never stores the complete message or the extraction's quoted source text.

Scoped extraction uses one strict Responses call and no tools. The field registry permits fixed value types, units and industry-specific codes. The application checks that the quote and any numerical value or date appear in the message before staging. An allowlisted customer API is the only confirmation boundary. It can edit or confirm a batch atomically. Proposal decisions use the owner row lock and a timeline fingerprint to prevent stale or concurrent requests from adding conflicting versions. Replaying the same confirmation returns its original fact. [PostgreSQL row locking](https://www.postgresql.org/docs/17/explicit-locking.html)

Date ranges are inclusive. A dated change can close an earlier overlapping version on the preceding day. It keeps that earlier version available for financial periods that overlap its effective range. A correction replaces an erroneous value over the same interval, and withdrawal removes a fact from active retrieval without erasing the audit history. An undated customer confirmation remains a separate observation and is excluded from period analysis. The recorded timestamp is the time of persistence and can differ from the explicitly reported effective date.

The read-only `get_business_context` tool receives the active, period-overlapping versions of allowed seeded or confirmed values. Each carries provenance and remains unverified as causal evidence. Values are revalidated before retrieval so malformed records cannot become model instructions. Agent questions do not automatically trigger extraction.

## Evidence validation and semantic review

The in-memory registry owns evidence by request, customer, statement and inclusive accounting dates. It types registered metrics separately from their presentation strings and records expense categories, units, eligibility, the selected cohort reference, diagnostic reliability, simulation assumptions and dated context provenance where applicable. The reference is local to the execution. Public evidence is a projection of cited rows, and provider evidence omits owner identifiers. No persistent evidence table is needed for the prototype. Runtime logs carry operational metadata and opt-in evaluation captures retain only synthetic evidence and responses.

Deterministic validation checks ownership, topic and evidence compatibility, exact metric IDs, category, capability, sign, units, method and simulation assumptions. It checks labelled currency, percent and percentage-point literals against structured numerical claims. Scope and the environment determine access regardless of the text supplied to the model. Free-form reasoning and the contextual meaning of a number require review.

One canonical rendered turnover, EBITDA or EBITDA-margin statement can bypass review when full attribution and a benchmark are available. Other generated answers go through a strict verdict using the original question, candidate, eligible evidence and capability state. The reviewer has no tools. A recoverable validation or semantic failure allows one correction with the same evidence and no tools. A permission violation or unavailable reviewer withholds the candidate. The existing 30-second overall deadline applies to all stages, and the shared token and tool limits stay in force.

## Customer-facing AI and request scope

The keyed React workspace loads profile and financial analysis independently. A cheap, provider-free availability request gates the deferred automatic overview. Its result stays in workspace memory across page changes, and a relevant context edit invalidates it without starting a new paid call. Expense insight requests are keyed by the selected expense and dispatched explicitly. Abort signals and response scope checks prevent a late answer from painting under the wrong company, statement or category.

The shared native dialog is nonmodal on desktop and full-screen modal on phones. It retains up to twelve exchanges for display in the open workspace and sends at most three bounded context pairs with a follow-up. These are untrusted context on the server. Path scope and freshly validated evidence still govern every claim. No conversations are written to browser storage or PostgreSQL.

Cited evidence is rendered as readable customer and aggregate metrics, categories, methods, limitations, simulation assumptions and dated context provenance. Speculative text stays separate from financial observations. The client can transfer a completed hypothetical scenario to the existing calculators if the validated category and input fit the supported controls. It does not calculate hypothetical EBITDA locally.

Business memory uses typed field definitions for editors and keeps proposal state distinct from confirmed facts. An explicit selected batch confirms or edits proposals transactionally via the existing API. Corrections and withdrawals retain history. The live browser harness uses the real API and a budgeted provider in a disposable PostgreSQL schema.

## Operational traces

Revision `0003` adds a PostgreSQL table for sanitised, request-level metadata. Existing agent and extraction timings feed the projection. Memory mutation routes record their result after the transaction, with statement scope where available. The application schedules writes as background work after responding. A failed trace write logs a safe error class and does not change the customer response.

`/api/v1/developer/requests` requires an enabled backend and a developer bearer token. The optional lazy-loaded React view is reachable directly at `/developer`. It reads bounded time-window aggregates and selected recent request stages from the same PostgreSQL database. It does not load offline evaluation files. Runtime traces do not store conversational text, prompts, financial values or tool payloads.
