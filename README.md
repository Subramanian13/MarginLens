# MarginLens

MarginLens is a profitability benchmarking prototype for the **Allica Bank AI Product Engineer assessment**. It helps an SME owner see how their EBITDA margin compares with similar businesses, understand which expense ratios contribute to the difference, and decide what to investigate before acting.

**[Watch the MarginLens demo](https://drive.google.com/drive/folders/1rmFZ9hxn_LtOhzg9FB-iYP8NjlEHqgS6?usp=sharing)**

![MarginLens overview for Meridian Transport showing a 5.00% EBITDA margin and an 11.10% peer benchmark](docs/screenshots/6-10-meridian-overview.png)

[Expense benchmarking](docs/screenshots/6-10-expense-benchmarking.png) · [AI investigation](docs/screenshots/6-10-staff-investigation.png) · [Hypothetical fuel scenario](docs/screenshots/6-10-fuel-simulation.png)

## Customer journey

1. **Compare profitability.** See the reported EBITDA margin, eligible peer benchmark and margin gap for the selected accounting period.
2. **Understand the gap.** Use the expense waterfall and category drill-down to see which ratios widen or offset the gap.
3. **Investigate.** Ask MarginLens to explain the comparison, separate observations from possible causes, and suggest which records to check.
4. **Add business context.** Review and confirm dated operational details. Later investigations can use the confirmed context, including earlier effective periods.
5. **Explore a what-if.** Adjust expenses in the manual or benchmark-reference simulator and inspect the hypothetical EBITDA impact.

All companies and financial records in the app are synthetic. The original Allica assessment dataset was reserved for separate feasibility work and is excluded from this repository. The generated reference dataset is reproducible. [Data provenance and methodology](docs/DATA_METHODOLOGY.md)

| Demo company | What it demonstrates |
| --- | --- |
| **Meridian Transport Ltd** | Default scenario. Below-peer profitability, full attribution, AI investigation, dated context and simulations. |
| **Atlas Transport Ltd** | Above-peer profitability with some expense ratios still above their peer equivalent. |
| **Oakfield Construction Ltd** | An eligible margin benchmark with missing detailed P&L, so expense attribution is unavailable. |
| **Summit Scaffolding Ltd** | Insufficient comparable peers for a personalised benchmark. Manual simulation still works with its reported expenses. |

## Run locally

Install Docker with the Compose plugin. Run the startup script from the repository root.

```sh
./scripts/start-demo.sh
```

Open [MarginLens](http://localhost:5173). The script starts the services, applies migrations, generates and seeds the synthetic data, and checks the local endpoints. The dashboard and calculators work without an OpenAI key. Run `docker compose down` to stop the services and keep the database volume.

To enable AI, copy [.env.example](.env.example) to an ignored local `.env` if you do not already have one. Set `OPENAI_API_KEY` there or use a shell secret manager. The generation and review models are configurable through `OPENAI_MODEL` and `AI_REVIEWER_MODEL`. The default for both is `gpt-6.2-sol` and requires access in your OpenAI project.

```sh
AI_ENABLED=true ./scripts/start-demo.sh --ai
```

Opening an AI-enabled overview can trigger a billable request. Optional local developer observability uses a separate access token and can be enabled independently. [Local development and test commands](docs/DEVELOPMENT.md) · [Developer observability](docs/OBSERVABILITY.md)

## How it works

The frontend uses React, TypeScript, Vite, Tailwind CSS, shadcn/ui and Recharts. The backend uses FastAPI, Pydantic, SQLAlchemy, Alembic and PostgreSQL. The optional AI service uses the OpenAI Python SDK and the Responses API with a bounded, custom tool harness.

```mermaid
flowchart LR
    UI["React customer dashboard"] --> API["FastAPI"]
    API --> Finance["Deterministic benchmarks and simulations"]
    API --> Memory["Business context review and confirmation"]
    Finance --> DB[("PostgreSQL")]
    Memory --> DB
    API --> AI["Optional AI investigation"]
    Finance -->|Scoped financial evidence| AI
    Memory -->|Period-relevant facts| AI
    AI --> Provider["OpenAI Responses API"]
    AI --> Review["Evidence checks and semantic review"]
    Review -->|Validated answer or limitation| API
```

**Financial methodology.** EBITDA margin is reported EBITDA divided by turnover. Peer selection matches industry code, accounting dates, currency and accounting basis, then applies turnover bands, a minimum cohort size and sensitivity checks. Expense contributions compare expense-to-turnover ratios over the same complete-P&L cohort and reconcile to the signed margin gap. The simulator recomputes EBITDA with changed expenses at fixed turnover. Its results are hypothetical. [Methodology](docs/DATA_METHODOLOGY.md) · [Architecture](docs/ARCHITECTURE.md)

**AI and memory.** The backend supplies scoped financial facts and aggregate peer evidence, validates numerical claims and citations, and uses a separate semantic review step for free-form analysis. Unsupported answers can be withheld. The AI can propose business details for review. Only explicit customer confirmation writes a fact, with provenance and an effective period. Customer-confirmed context is self-reported and can inform investigations without establishing causation. [Product design](docs/PRODUCT_SPEC.md) · [Safety and limitations](docs/SAFETY.md)

## Verification and production considerations

- **Offline.** 239 backend tests, including PostgreSQL integration, and 37 frontend tests passed. The frontend production build and isolated Compose startup, migrations, seeding and four demo profiles were checked.
- **Live AI.** Separate, bounded evaluations on synthetic scenarios assessed supported answers, refusals, and limitations. The reports include withheld answers and reviewer misses. [AI evaluation](docs/AI_EVALUATION.md) · [Detailed verification and milestone history](docs/README.md)

This is a local prototype. A production deployment would need authenticated tenant isolation, data permissions and governance, tests on representative financial data, stronger aggregate privacy controls and broader AI evaluation. The synthetic cohort does not establish industry representativeness, and the annual comparison cannot diagnose an operating cause. [Key engineering decisions](docs/DECISION_LOG.md)
