import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from pydantic import BaseModel, Field, ValidationError

from app.financial.demos import REFERENCE_SOURCES, SUPPLEMENTARY_DEMO, SUPPLEMENTARY_IDS
from app.financial.models import Company, Expense, FinancialStatement
from app.financial.schemas import ExpenseRecord, StatementRecord
from app.financial.taxonomy import CATEGORIES, INDUSTRIES
from app.financial.validation import expense_integrity_errors

from .policy import BenchmarkPolicy

class PnlCoverage(BaseModel):
    comparable: bool
    reported_zero: list[str]
    missing: list[str]
    non_applicable: list[str]
    unclassified: list[str]
    reported_amounts: dict[str, Decimal] = Field(default_factory=dict, exclude=True)

    def exhaustive_amounts(self) -> dict[str, Decimal] | None:
        if not self.comparable:
            return None
        return self.reported_amounts | dict.fromkeys(self.non_applicable, Decimal("0.00"))


@dataclass(frozen=True)
class Peer:
    statement: StatementRecord
    distance: Fraction
    pnl: PnlCoverage


@dataclass
class CohortSelection:
    exact_sic_population: int = 0
    period_compatible_population: int = 0
    financially_eligible_population: int = 0
    exclusions: Counter[str] = field(default_factory=Counter)
    preferred: list[Peer] = field(default_factory=list)
    expanded: list[Peer] = field(default_factory=list)
    selected: list[Peer] = field(default_factory=list)
    tolerance: Decimal | None = None


def valid_sic(sic_code: str) -> bool:
    return re.fullmatch(r"[0-9]{5}", sic_code) is not None


def turnover_distance(peer_turnover: Decimal, customer_turnover: Decimal) -> Fraction:
    return abs(Fraction(peer_turnover) - Fraction(customer_turnover)) / Fraction(customer_turnover)


def check_expenses(
    statement: StatementRecord, sic_code: str, expenses: list[Expense],
) -> tuple[PnlCoverage, bool]:
    industry = INDUSTRIES.get(sic_code) if statement.source in (*REFERENCE_SOURCES, SUPPLEMENTARY_DEMO) else None
    required = set(industry.weights) if industry else set()
    lines = []
    invalid = False
    try:
        lines = [ExpenseRecord.model_validate(row) for row in expenses]
    except ValidationError:
        invalid = True

    reported = {line.category_id for line in lines}
    if len(reported) != len(lines) or any(
        line.statement_id != statement.statement_id or line.source != statement.source
        or line.category_id not in CATEGORIES for line in lines
    ):
        invalid = True
    invalid = invalid or bool(expense_integrity_errors(statement, lines, required))

    # Applicability comes from the synthetic chart for this SIC, never from row absence.
    outside_scope = set(CATEGORIES) - required if industry else set()
    unclassified = (reported & outside_scope) if industry else set(CATEGORIES)
    missing = required - reported
    return PnlCoverage(
        comparable=statement.has_detailed_pnl and bool(required) and not invalid and not unclassified,
        reported_zero=sorted(line.category_id for line in lines if line.amount == 0),
        missing=sorted(missing),
        non_applicable=sorted(outside_scope - reported),
        unclassified=sorted(unclassified),
        reported_amounts={line.category_id: line.amount for line in lines},
    ), invalid


def select_cohort(
    customer: Company,
    statement: StatementRecord,
    companies: list[Company],
    statements: list[FinancialStatement],
    expenses: dict[str, list[Expense]],
    policy: BenchmarkPolicy,
) -> CohortSelection:
    result = CohortSelection()
    exact = {}
    for company in companies:
        if company.company_id == customer.company_id:
            result.exclusions["customer"] += 1
        elif not valid_sic(customer.sic_code) or company.sic_code != customer.sic_code:
            result.exclusions["different_sic"] += 1
        elif company.source == SUPPLEMENTARY_DEMO or company.company_id in SUPPLEMENTARY_IDS:
            result.exclusions["supplementary_demo"] += 1
        elif company.source not in REFERENCE_SOURCES:
            result.exclusions["non_synthetic_company"] += 1
        else:
            exact[company.company_id] = company
    result.exact_sic_population = len(exact)

    by_company: dict[str, list[FinancialStatement]] = {}
    for row in statements:
        if row.company_id in exact and (row.period_start, row.period_end) == (statement.period_start, statement.period_end):
            by_company.setdefault(row.company_id, []).append(row)
    result.period_compatible_population = len(by_company)
    result.exclusions["no_matching_period"] = len(exact) - len(by_company)

    eligible = []
    for company_id, candidates in by_company.items():
        if len(candidates) != 1:
            result.exclusions["duplicate_period_statements"] += 1
            continue
        row = candidates[0]
        if row.currency != statement.currency:
            result.exclusions["incompatible_currency"] += 1
            continue
        if row.accounting_basis != statement.accounting_basis:
            result.exclusions["incompatible_accounting_basis"] += 1
            continue
        if row.source != exact[company_id].source:
            result.exclusions["inconsistent_source"] += 1
            continue
        try:
            record = StatementRecord.model_validate(row)
        except ValidationError:
            result.exclusions["invalid_statement"] += 1
            continue
        if record.turnover == 0:
            result.exclusions["nonpositive_turnover"] += 1
            continue
        pnl, invalid = check_expenses(record, customer.sic_code, expenses.get(record.statement_id, []))
        if invalid:
            result.exclusions["invalid_expense_detail"] += 1
            continue
        eligible.append(Peer(record, turnover_distance(record.turnover, statement.turnover), pnl))

    eligible.sort(key=lambda peer: (peer.distance, peer.statement.company_id, peer.statement.statement_id))
    result.financially_eligible_population = len(eligible)
    result.preferred = [peer for peer in eligible if peer.distance <= Fraction(policy.preferred_turnover_tolerance)]
    result.expanded = [peer for peer in eligible if peer.distance <= Fraction(policy.expanded_turnover_tolerance)]
    result.exclusions["outside_expanded_tolerance"] = len(eligible) - len(result.expanded)
    if len(result.preferred) >= policy.minimum_peers:
        result.selected = result.preferred
        result.tolerance = policy.preferred_turnover_tolerance
    elif len(result.expanded) >= policy.minimum_peers:
        result.selected = result.expanded
        result.tolerance = policy.expanded_turnover_tolerance
    return result
