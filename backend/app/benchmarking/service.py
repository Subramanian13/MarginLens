from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.financial.service import find_demo_statement
from app.financial.schemas import Money, NonnegativeMoney, StatementRecord

from .attribution import Attribution, evaluate_attribution
from .cohort import CohortSelection, Peer, PnlCoverage, check_expenses, select_cohort, valid_sic
from .policy import BenchmarkPolicy
from .repository import (
    get_exact_sic_companies, get_expense_groups, get_period_statements,
)
from .schemas import BenchmarkResponse, Limitation, SupplementaryStatistics
from .statistics import CohortStatistics, calculate_statistics, quantile, rounded

turnover_type = TypeAdapter(NonnegativeMoney)
ebitda_type = TypeAdapter(Money)


class CohortDiagnostics(BaseModel):
    tolerance: Decimal | None
    peer_count: int
    complete_pnl_count: int
    statistics: CohortStatistics | None


class BenchmarkDiagnostics(BaseModel):
    exact_sic_population: int
    period_compatible_population: int
    financially_eligible_population: int
    exclusions: dict[str, int]
    preferred: CohortDiagnostics
    expanded: CohortDiagnostics
    selected: CohortDiagnostics
    customer_pnl: PnlCoverage | None
    complete_candidate: CohortDiagnostics | None
    expense_statistics: dict[str, CohortStatistics]


@dataclass(frozen=True)
class BenchmarkResult:
    response: BenchmarkResponse
    diagnostics: BenchmarkDiagnostics
    attribution: Attribution | None
    peer_margin: Fraction | None
    simulation_statement: StatementRecord | None


def available_money(value: object, adapter: TypeAdapter) -> Decimal | None:
    try:
        return adapter.validate_python(value)
    except ValidationError:
        return None


def get_benchmark(
    session: Session, company_id: str, statement_id: str | None, policy: BenchmarkPolicy,
) -> BenchmarkResult | None:
    demo = find_demo_statement(session, company_id, statement_id)
    if demo is None:
        return None
    company, statement = demo
    response = BenchmarkResponse(
        statement_id=statement.statement_id,
        period_start=statement.period_start,
        period_end=statement.period_end,
        customer_turnover=available_money(statement.turnover, turnover_type),
        customer_ebitda=available_money(statement.reported_ebitda, ebitda_type),
        customer_margin=None,
        availability="unavailable",
        selected_method=None,
        benchmark_margin=None,
        supplementary_statistics=None,
        selected_turnover_tolerance=None,
        peer_count=None,
        reliability="customer_ineligible",
        limitations=[],
        preliminary_detailed_pnl_eligible=False,
        policy_version=policy.version,
        minimum_peer_count=policy.minimum_peers,
    )

    selection = CohortSelection()
    customer_pnl = None
    simulation_statement = None
    try:
        record = StatementRecord.model_validate(statement)
    except ValidationError:
        record = None
    if record is not None and record.turnover > 0:
        response.customer_margin = rounded(Fraction(record.reported_ebitda) / Fraction(record.turnover))
        customer_expenses = get_expense_groups(session, {record.statement_id})
        customer_pnl, invalid = check_expenses(record, company.sic_code, customer_expenses.get(record.statement_id, []))
        if invalid:
            response.limitations.append(Limitation.CUSTOMER_INELIGIBLE)
        else:
            if record.has_detailed_pnl:
                simulation_statement = record
            if not valid_sic(company.sic_code):
                response.limitations.append(Limitation.UNSUPPORTED_SIC)
        if not response.limitations:
            companies = get_exact_sic_companies(session, company.sic_code)
            rows = get_period_statements(session, {row.company_id for row in companies}, statement)
            expenses = get_expense_groups(session, {row.statement_id for row in rows if row.company_id != company_id})
            selection = select_cohort(company, record, companies, rows, expenses, policy)
    else:
        response.limitations.append(Limitation.CUSTOMER_INELIGIBLE)

    preferred = summarize(selection.preferred, policy.preferred_turnover_tolerance, policy)
    expanded = summarize(selection.expanded, policy.expanded_turnover_tolerance, policy)
    selected, complete, expense_statistics, attribution, peer_margin = choose_benchmark(
        response, record, customer_pnl, selection, policy,
    )
    response.manual_simulation_available = simulation_statement is not None
    if peer_margin is not None and record is not None:
        response.margin_gap = rounded(peer_margin - Fraction(record.reported_ebitda) / Fraction(record.turnover))
    return BenchmarkResult(
        response=response,
        diagnostics=BenchmarkDiagnostics(
            exact_sic_population=selection.exact_sic_population,
            period_compatible_population=selection.period_compatible_population,
            financially_eligible_population=selection.financially_eligible_population,
            exclusions=dict(sorted(selection.exclusions.items())),
            preferred=preferred, expanded=expanded, selected=selected, customer_pnl=customer_pnl,
            complete_candidate=complete, expense_statistics=expense_statistics,
        ),
        attribution=attribution, peer_margin=peer_margin, simulation_statement=simulation_statement,
    )


def summarize(peers: list[Peer], tolerance: Decimal | None, policy: BenchmarkPolicy) -> CohortDiagnostics:
    return CohortDiagnostics(
        tolerance=tolerance, peer_count=len(peers), complete_pnl_count=sum(peer.pnl.comparable for peer in peers),
        statistics=calculate_statistics([peer.statement for peer in peers], policy),
    )


def choose_benchmark(
    response: BenchmarkResponse, record: StatementRecord | None, customer_pnl: PnlCoverage | None,
    selection: CohortSelection, policy: BenchmarkPolicy,
) -> tuple[CohortDiagnostics, CohortDiagnostics | None, dict[str, CohortStatistics], Attribution | None, Fraction | None]:
    complete = None
    expense_statistics = {}
    attribution = None
    selected_peers = selection.selected
    tolerance = selection.tolerance
    customer_eligible = not response.limitations
    if record is None or not record.has_detailed_pnl:
        response.limitations.append(Limitation.PNL_MISSING if record is not None else Limitation.PNL_INCOMPARABLE)
    elif customer_pnl is None or not customer_pnl.comparable:
        response.limitations.append(Limitation.PNL_INCOMPARABLE)
    elif customer_eligible:
        preferred_pnl = [peer for peer in selection.preferred if peer.pnl.comparable]
        if len(preferred_pnl) >= policy.minimum_peers:
            complete_peers = preferred_pnl
            pnl_tolerance = policy.preferred_turnover_tolerance
        else:
            complete_peers = [peer for peer in selection.expanded if peer.pnl.comparable]
            pnl_tolerance = policy.expanded_turnover_tolerance
        complete = summarize(complete_peers, pnl_tolerance, policy)
        if len(complete_peers) < policy.minimum_peers:
            response.limitations.append(Limitation.PNL_INSUFFICIENT)
        else:
            attempt = evaluate_attribution(record, customer_pnl, complete_peers, complete.statistics, policy)
            expense_statistics = attempt.diagnostics
            attribution = attempt.attribution
            if attribution is not None:
                selected_peers = complete_peers
                tolerance = pnl_tolerance
            elif attempt.limitation is not None:
                response.limitations.append(attempt.limitation)

    selected = complete if attribution is not None else summarize(selected_peers, tolerance, policy)
    if customer_eligible:
        apply_reliability(response, selected, policy)
    if response.selected_method is not None and tolerance == policy.expanded_turnover_tolerance:
        response.limitations.append(Limitation.EXPANDED_TOLERANCE)
    if attribution is not None:
        response.capability = "full_attribution"
        response.preliminary_detailed_pnl_eligible = True
        if any(stats.sensitivity == "moderate" for stats in expense_statistics.values()):
            response.reliability = "moderate_sensitivity"
            response.limitations.append(Limitation.EXPENSE_MODERATE_SENSITIVITY)
    elif response.selected_method is not None:
        response.capability = "margin_only"
        if response.selected_method == "median":
            response.limitations.append(Limitation.PNL_REQUIRES_MEAN)

    peer_margin = None
    if response.selected_method is not None:
        margins = [Fraction(peer.statement.reported_ebitda) / Fraction(peer.statement.turnover) for peer in selected_peers]
        peer_margin = (
            sum(margins) / len(margins) if response.selected_method == "arithmetic_mean"
            else quantile(sorted(margins), Fraction(1, 2))
        )
    return selected, complete, expense_statistics, attribution, peer_margin


def apply_reliability(response: BenchmarkResponse, selected: CohortDiagnostics, policy: BenchmarkPolicy) -> None:
    stats = selected.statistics
    if selected.peer_count < policy.minimum_peers:
        response.reliability = "insufficient_peers"
        response.limitations.append(Limitation.INSUFFICIENT_PEERS)
    elif stats is None or stats.sensitivity is None:
        response.reliability = "diagnostic_unavailable"
        response.limitations.append(Limitation.DIAGNOSTIC_UNAVAILABLE)
    elif stats.sensitivity == "high":
        response.limitations.append(Limitation.HIGH_SENSITIVITY)
        if stats.median_stable:
            response.availability = "median_only"
            response.selected_method = "median"
            response.benchmark_margin = stats.median_margin
            response.reliability = "median_fallback"
        else:
            response.reliability = "unstable"
            response.limitations.append(Limitation.UNSTABLE_MEDIAN)
    else:
        response.availability = "mean_available"
        response.selected_method = "arithmetic_mean"
        response.benchmark_margin = stats.mean_margin
        response.reliability = "low_sensitivity"
        if stats.sensitivity == "moderate":
            response.reliability = "moderate_sensitivity"
            response.limitations.append(Limitation.MODERATE_SENSITIVITY)
        response.supplementary_statistics = SupplementaryStatistics(
            median_margin=stats.median_margin,
            first_quartile=stats.first_quartile,
            third_quartile=stats.third_quartile,
            interquartile_range=stats.interquartile_range,
        )

    if response.selected_method is not None:
        response.selected_turnover_tolerance = selected.tolerance
        response.peer_count = selected.peer_count
