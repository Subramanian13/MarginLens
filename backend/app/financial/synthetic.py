from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from random import Random

from .schemas import CategoryRecord, CompanyRecord, ContextRecord, Dataset, ExpenseRecord, StatementRecord
from .taxonomy import CATEGORIES, INDUSTRIES

DATASET_VERSION = "6.2.0"
DEFAULT_SEED = 620
CURRENT_PERIOD = (date(2025, 4, 1), date(2026, 3, 31))
PRIOR_PERIOD = (date(2024, 4, 1), date(2025, 3, 31))
DEMO_IDS = ("SME-001", "SME-002", "SME-003")
SYNTHETIC = "synthetic"
DEMO = "synthetic_demo"

# Each cohort reserves 40 other companies in the requested year and turnover band.
COVERAGE = {
    "SME-001": ("49410", 1_000_000, 3_000_000),
    "SME-002": ("41202", 1_500_000, 4_500_000),
}

ATLAS_EXPENSES = {
    "staff": 640_000, "fuel": 360_000, "maintenance": 160_000,
    "insurance": 100_000, "premises": 120_000, "other": 380_000,
}

DEMOS = (
    ("SME-001", "Atlas Transport Ltd", "49410", 25, 2_000_000, 240_000, True),
    ("SME-002", "Oakfield Construction Ltd", "41202", None, 3_000_000, 300_000, False),
    ("SME-003", "Summit Scaffolding Ltd", "43991", None, 800_000, 112_000, True),
)
ATLAS_CONTEXT = {
    "fleet_size": 20, "vehicle_ownership": "owned",
    "driver_employment_model": "directly employed", "fuel_procurement_model": "unknown",
}

ASSUMPTIONS = {
    "provenance": "All identities and records are fictional. Distributions are illustrative assumptions.",
    "accounting": "GBP accrual. Turnover less operating expenses equals EBITDA for complete statements.",
    "periods": "Two April-to-March periods for other companies. Each demo has the 2025/26 period.",
    "margins": "Triangular target in basis points (-1800, 3400, 1150), with a deliberate -6500 bps case.",
    "turnover": "Whole-pound draws by industry, with coverage cohorts and one GBP 45m freight case.",
    "employees": "Illustrative turnover-to-headcount estimate. Some values are absent.",
    "expense_weights": "Industry weights varied independently by 75–125%; integer pennies allocated by largest remainder.",
    "completeness": "About 12% of non-cohort statements omit expense detail. Explicit zeros remain records.",
    "context": "Optional, unconfirmed, and intentionally sparse. Dates represent inclusive effective windows.",
    "coverage": "40 guaranteed other complete companies in each demo A and B coverage band. Coverage is a dataset check.",
}


def allocate_expenses(total: Decimal, weights: dict[str, int]) -> dict[str, Decimal]:
    pennies = int(total * 100)
    weight_sum = sum(weights.values())
    shares = {key: divmod(pennies * weight, weight_sum) for key, weight in weights.items()}
    remainder = pennies - sum(share for share, _ in shares.values())
    order = sorted(shares, key=lambda key: (-shares[key][1], key))
    extra = set(order[:remainder])
    return {
        key: (Decimal(share + (key in extra)) / 100).quantize(Decimal("0.01"))
        for key, (share, _) in shares.items()
    }


def generate(seed: int = DEFAULT_SEED) -> Dataset:
    rng = Random(seed)
    dataset = Dataset(
        companies=[], statements=[], expenses=[], contexts=[],
        categories=[CategoryRecord(category_id=key, display_name=name) for key, name in CATEGORIES.items()],
    )

    def add_statement(
        company: CompanyRecord, period: tuple[date, date], turnover: int,
        ebitda: Decimal, amounts: dict[str, Decimal] | None,
    ) -> None:
        statement_id = f"{company.company_id}-{period[1].year}"
        dataset.statements.append(StatementRecord(
            statement_id=statement_id, company_id=company.company_id,
            period_start=period[0], period_end=period[1],
            turnover=Decimal(turnover).quantize(Decimal("0.01")), reported_ebitda=ebitda,
            currency="GBP", accounting_basis="accrual", source=company.source,
            has_detailed_pnl=amounts is not None,
        ))
        for key, amount in (amounts or {}).items():
            dataset.expenses.append(ExpenseRecord(
                expense_id=f"{statement_id}-{key}", statement_id=statement_id,
                category_id=key, amount=amount, source=company.source,
            ))

    demo_expenses = {
        "SME-001": {key: Decimal(value).quantize(Decimal("0.01")) for key, value in ATLAS_EXPENSES.items()},
        "SME-003": allocate_expenses(Decimal(688_000), INDUSTRIES["43991"].weights),
    }
    for company_id, name, sic, employees, turnover, ebitda, _ in DEMOS:
        company = CompanyRecord(
            company_id=company_id, company_name=name, industry=INDUSTRIES[sic].activity,
            sic_code=sic, employee_count=employees, is_demo_customer=True, source=DEMO,
        )
        dataset.companies.append(company)
        add_statement(
            company, CURRENT_PERIOD, turnover, Decimal(ebitda).quantize(Decimal("0.01")),
            demo_expenses.get(company_id),
        )

    for key, value in ATLAS_CONTEXT.items():
        dataset.contexts.append(ContextRecord(
            context_id=f"SME-001-{key}", company_id="SME-001", context_key=key,
            context_value={"value": value}, effective_from=CURRENT_PERIOD[0], effective_until=None,
            source=DEMO, confirmation_status="unconfirmed",
        ))

    bands = {sic: (low, high) for sic, low, high in COVERAGE.values()}
    demo_sics = {row[2] for row in DEMOS}
    for sic, industry in INDUSTRIES.items():
        for index in range(industry.population - (sic in demo_sics)):
            company_id = f"SYN-{sic}-{index + 1:03}"
            anchored = sic in bands and index < 40
            turnover = rng.randint(*(bands[sic] if anchored else industry.turnover_range))
            extreme = sic == "49410" and index == 40
            if extreme:
                turnover = 45_000_000
            company = CompanyRecord(
                company_id=company_id, company_name=f"Synthetic {industry.activity} {index + 1:03} Ltd",
                industry=industry.activity, sic_code=sic, is_demo_customer=False, source=SYNTHETIC,
                employee_count=None if rng.randrange(10) == 0 else max(1, turnover // rng.randint(60_000, 160_000)),
            )
            dataset.companies.append(company)
            for period, revenue in ((PRIOR_PERIOD, turnover * rng.randint(78, 110) // 100), (CURRENT_PERIOD, turnover)):
                margin_bps = int(rng.triangular(-1800, 3400, 1150))
                if extreme and period == CURRENT_PERIOD:
                    margin_bps = -6500
                ebitda = (Decimal(revenue) * margin_bps / 10_000).quantize(Decimal("0.01"), ROUND_HALF_UP)
                amounts = None
                if (anchored and period == CURRENT_PERIOD) or extreme or rng.randrange(100) >= 12:
                    weights = {key: weight * rng.randint(75, 125) for key, weight in industry.weights.items()}
                    if index == 0 and period == CURRENT_PERIOD:
                        weights["insurance"] = 0
                    amounts = allocate_expenses(Decimal(revenue) - ebitda, weights)
                add_statement(company, period, revenue, ebitda, amounts)

            if rng.randrange(12) == 0:
                dataset.contexts.append(ContextRecord(
                    context_id=f"{company_id}-operating-model", company_id=company_id,
                    context_key="operating_model", context_value={"operating_sites": rng.randint(1, 4)},
                    effective_from=PRIOR_PERIOD[0], effective_until=None,
                    source=SYNTHETIC, confirmation_status="unconfirmed",
                ))
    return dataset
