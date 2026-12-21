from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .schemas import Dataset, ExpenseRecord, StatementRecord
from .synthetic import (
    ATLAS_CONTEXT, ATLAS_EXPENSES, COVERAGE, CURRENT_PERIOD, DEMO, DEMOS, DEMO_IDS,
    PRIOR_PERIOD, SYNTHETIC,
)
from .taxonomy import CATEGORIES, INDUSTRIES


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    incomplete: list[str] = field(default_factory=list)
    unusual: dict[str, list[str]] = field(default_factory=dict)


def expense_integrity_errors(
    statement: StatementRecord, lines: list[ExpenseRecord], required_categories: set[str],
) -> list[str]:
    if not statement.has_detailed_pnl:
        return ["expense records present without detailed P&L"] if lines else []
    errors = []
    if not lines or required_categories - {line.category_id for line in lines}:
        errors.append("missing required expense categories for complete P&L")
    if statement.turnover - sum((line.amount for line in lines), Decimal(0)) != statement.reported_ebitda:
        errors.append("operating expenses do not reconcile to EBITDA")
    return errors


def validate(dataset: Dataset) -> ValidationReport:
    """Validate relationships and accounting rules after Pydantic validates fields."""
    report = ValidationReport()

    keys = {
        "company ID": [row.company_id for row in dataset.companies],
        "statement ID": [row.statement_id for row in dataset.statements],
        "company period": [(row.company_id, row.period_start, row.period_end) for row in dataset.statements],
        "category ID": [row.category_id for row in dataset.categories],
        "category display name": [row.display_name for row in dataset.categories],
        "expense ID": [row.expense_id for row in dataset.expenses],
        "statement expense category": [(row.statement_id, row.category_id) for row in dataset.expenses],
        "context ID": [row.context_id for row in dataset.contexts],
        "context version": [(row.company_id, row.context_key, row.effective_from) for row in dataset.contexts],
    }
    for label, values in keys.items():
        report.errors.extend(f"Duplicate {label} {value}" for value, count in Counter(values).items() if count > 1)

    companies = {row.company_id: row for row in dataset.companies}
    statements = set(keys["statement ID"])
    categories = set(keys["category ID"])
    expenses: dict[str, list[ExpenseRecord]] = defaultdict(list)
    for row in dataset.expenses:
        if row.statement_id not in statements or row.category_id not in categories:
            report.errors.append(f"{row.expense_id}: unknown statement or expense category")
        expenses[row.statement_id].append(row)

    for row in dataset.contexts:
        if row.company_id not in companies:
            report.errors.append(f"{row.context_id}: unknown company")

    for row in dataset.statements:
        company = companies.get(row.company_id)
        if company is None:
            report.errors.append(f"{row.statement_id}: unknown company")
        if not row.has_detailed_pnl:
            report.incomplete.append(row.statement_id)
        industry = INDUSTRIES.get(company.sic_code) if company else None
        required = set(industry.weights) if industry else set()
        report.errors.extend(
            f"{row.statement_id}: {reason}"
            for reason in expense_integrity_errors(row, expenses[row.statement_id], required)
        )

        observations = []
        if row.turnover == 0:
            observations.append("zero turnover, margin undefined")
        if row.reported_ebitda < 0:
            observations.append("negative EBITDA")
        if row.reported_ebitda > row.turnover:
            observations.append("EBITDA exceeds turnover")
        if observations:
            report.unusual[row.statement_id] = observations
    return report


def coverage_counts(dataset: Dataset) -> dict[str, int]:
    companies = {row.company_id: row for row in dataset.companies}
    counts = {}
    for demo_id, (sic, low, high) in COVERAGE.items():
        counts[demo_id] = len({
            row.company_id for row in dataset.statements
            if row.company_id != demo_id and row.company_id in companies
            and companies[row.company_id].sic_code == sic
            and (row.period_start, row.period_end) == CURRENT_PERIOD
            and low <= row.turnover <= high and row.has_detailed_pnl
        })
    return counts


def validate_synthetic(dataset: Dataset) -> ValidationReport:
    report = validate(dataset)
    if Counter(row.sic_code for row in dataset.companies) != {
        sic: industry.population for sic, industry in INDUSTRIES.items()
    }:
        report.errors.append("Company population differs from the required SIC distribution")
    if {row.company_id for row in dataset.companies if row.is_demo_customer} != set(DEMO_IDS):
        report.errors.append("Demo IDs differ from the required profiles")
    if {row.category_id: row.display_name for row in dataset.categories} != CATEGORIES:
        report.errors.append("Expense taxonomy differs from the standard categories")
    company_sources = {row.company_id: row.source for row in dataset.companies}
    statement_sources = {row.statement_id: row.source for row in dataset.statements}
    if (
        any(row.source != (DEMO if row.is_demo_customer else SYNTHETIC) for row in dataset.companies)
        or any(row.source != company_sources.get(row.company_id) for row in dataset.statements)
        or any(row.source != statement_sources.get(row.statement_id) for row in dataset.expenses)
        or any(row.source != company_sources.get(row.company_id) or row.confirmation_status != "unconfirmed"
               for row in dataset.contexts)
    ):
        report.errors.append("Missing or inconsistent synthetic provenance")
    company_by_id = {row.company_id: row for row in dataset.companies}
    by_company = defaultdict(list)
    for row in dataset.statements:
        by_company[row.company_id].append(row)
    for company in dataset.companies:
        expected_periods = {CURRENT_PERIOD} if company.is_demo_customer else {CURRENT_PERIOD, PRIOR_PERIOD}
        actual_periods = {(row.period_start, row.period_end) for row in by_company[company.company_id]}
        if actual_periods != expected_periods:
            report.errors.append(f"{company.company_id}: unexpected statement periods")

    for company_id, name, sic, employees, turnover, ebitda, detailed in DEMOS:
        company = company_by_id.get(company_id)
        statements = by_company[company_id]
        if company is None or (company.company_name, company.sic_code, company.employee_count) != (name, sic, employees):
            report.errors.append(f"{company_id}: incorrect demo company details")
        if len(statements) != 1 or (
            statements[0].turnover, statements[0].reported_ebitda, statements[0].has_detailed_pnl
        ) != (turnover, ebitda, detailed):
            report.errors.append(f"{company_id}: incorrect demo financial details")
    atlas_ids = {row.statement_id for row in by_company["SME-001"]}
    atlas_expenses = {row.category_id: row.amount for row in dataset.expenses if row.statement_id in atlas_ids}
    if atlas_expenses != ATLAS_EXPENSES:
        report.errors.append("SME-001: incorrect demo expense amounts")
    atlas_context = {
        row.context_key: row.context_value for row in dataset.contexts
        if row.company_id == "SME-001" and row.effective_from == CURRENT_PERIOD[0] and row.effective_until is None
    }
    if atlas_context != {key: {"value": value} for key, value in ATLAS_CONTEXT.items()}:
        report.errors.append("SME-001: incorrect seeded demo context")
    for demo_id, count in coverage_counts(dataset).items():
        if count < 35:
            report.errors.append(f"{demo_id}: fewer than 35 other companies meet the dataset coverage requirement")
    return report
