from decimal import Decimal

from .schemas import CategoryRecord, CompanyRecord, ContextRecord, Dataset, ExpenseRecord, StatementRecord
from .synthetic import CURRENT_PERIOD, DEMO, DEMO_IDS, SYNTHETIC
from .taxonomy import CATEGORIES, INDUSTRIES

MERIDIAN_ID = "SME-004"
SUPPLEMENTARY_DEMO = "synthetic_demo_supplement"
DEMO_ACCESS = dict.fromkeys(DEMO_IDS, DEMO) | {MERIDIAN_ID: SUPPLEMENTARY_DEMO}
SUPPLEMENTARY_IDS = tuple(key for key, source in DEMO_ACCESS.items() if source == SUPPLEMENTARY_DEMO)
REFERENCE_SOURCES = (SYNTHETIC, DEMO)


def generate_meridian() -> Dataset:
    sic = "49410"
    statement_id = f"{MERIDIAN_ID}-{CURRENT_PERIOD[1].year}"
    source = SUPPLEMENTARY_DEMO
    expenses = {
        "staff": 700_000, "fuel": 440_000, "maintenance": 200_000,
        "insurance": 100_000, "premises": 140_000, "other": 320_000,
    }
    context = {
        "fleet_size": 22, "vehicle_ownership": "owned",
        "driver_employment_model": "directly employed", "fuel_procurement_model": "unknown",
    }
    return Dataset(
        companies=[CompanyRecord(
            company_id=MERIDIAN_ID, company_name="Meridian Transport Ltd", industry=INDUSTRIES[sic].activity,
            sic_code=sic, employee_count=28, is_demo_customer=True, source=source,
        )],
        statements=[StatementRecord(
            statement_id=statement_id, company_id=MERIDIAN_ID, period_start=CURRENT_PERIOD[0],
            period_end=CURRENT_PERIOD[1], turnover=Decimal("2000000.00"), reported_ebitda=Decimal("100000.00"),
            currency="GBP", accounting_basis="accrual", source=source, has_detailed_pnl=True,
        )],
        categories=[CategoryRecord(category_id=key, display_name=value) for key, value in CATEGORIES.items()],
        expenses=[ExpenseRecord(
            expense_id=f"{statement_id}-{key}", statement_id=statement_id,
            category_id=key, amount=Decimal(value).quantize(Decimal("0.01")), source=source,
        ) for key, value in expenses.items()],
        contexts=[ContextRecord(
            context_id=f"{MERIDIAN_ID}-{key}", company_id=MERIDIAN_ID, context_key=key,
            context_value={"value": value}, effective_from=CURRENT_PERIOD[0], effective_until=None,
            source=source, confirmation_status="unconfirmed",
        ) for key, value in context.items()],
    )
