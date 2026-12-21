from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from app.benchmarking.simulation import CategoryRequest, ManualRequest, benchmark_simulation, manual_simulation
from app.financial.taxonomy import CATEGORIES

from .context import Snapshot
from .schemas import SIMULATION_CAVEATS, EvidenceData, EvidenceKind, Metric, StrictModel, Unit


def metric(value: Decimal | int, unit: Unit) -> Metric:
    if unit == "GBP":
        display = f"£{value:,.2f}" if value >= 0 else f"-£{abs(value):,.2f}"
    elif unit == "ratio_delta":
        display = f"{value * 100:+.2f} pp"
    elif unit == "ratio":
        display = f"{value * 100:.2f}%"
    else:
        display = str(value)
    return Metric(value=format(value, "f") if isinstance(value, Decimal) else str(value), unit=unit, display=display)


def metrics(**values: tuple[Decimal | int | None, Unit]) -> dict[str, Metric]:
    return {name: metric(value, unit) for name, (value, unit) in values.items() if value is not None}


def make_data(kind: EvidenceKind, *, available: bool = True, numbers=None, **details) -> EvidenceData:
    return EvidenceData(
        kind=kind, source="deterministic_financial_service", available=available,
        metrics=numbers or {}, details=details,
    )


def summary(snapshot: Snapshot, _) -> EvidenceData:
    row = snapshot.benchmark.response
    return make_data(
        "summary", numbers=metrics(turnover=(row.customer_turnover, "GBP"), ebitda=(row.customer_ebitda, "GBP"),
                                   ebitda_margin=(row.customer_margin, "ratio")),
        accounting_period=[snapshot.scope.period_start.isoformat(), snapshot.scope.period_end.isoformat()],
        detailed_pnl_available=snapshot.detailed_pnl, currency="GBP",
    )


def benchmark(snapshot: Snapshot, _) -> EvidenceData:
    row = snapshot.benchmark.response
    totals = snapshot.benchmark.attribution.totals if snapshot.benchmark.attribution else None
    return make_data(
        "benchmark", available=snapshot.scope.benchmark_available,
        numbers=metrics(
            peer_margin=(row.benchmark_margin, "ratio"), peer_count=(row.peer_count, "count"),
            turnover_tolerance=(row.selected_turnover_tolerance, "ratio"),
            gap_peer_minus_customer=(row.margin_gap, "ratio_delta"),
            gap_equivalent=(totals.monetary_equivalent if totals else None, "GBP"),
        ),
        method=row.selected_method, reliability=row.reliability,
        limitations=[code for code in row.limitations if not code.startswith((
            "COMPLETE_PNL_", "CUSTOMER_PNL_", "PNL_REQUIRES_", "ATTRIBUTION_", "EXPENSE_",
        ))],
    )


def breakdown(snapshot: Snapshot, _) -> EvidenceData:
    attribution = snapshot.benchmark.attribution
    if attribution is None:
        return make_data("expense_breakdown", available=False, limitations=snapshot.benchmark.response.limitations)
    numbers = metrics(
        all_positive_contributions=(attribution.totals.positive_contributions, "ratio_delta"),
        all_negative_contributions=(attribution.totals.negative_contributions, "ratio_delta"),
    )
    categories = []
    for row in attribution.expenses:
        key = row.category_id
        categories.append({"category_id": key, "status": row.customer_status})
        numbers.update({
            f"{key}.customer_ratio": metric(row.customer_ratio, "ratio"),
            f"{key}.peer_ratio": metric(row.peer_mean_ratio, "ratio"),
            f"{key}.contribution": metric(row.contribution, "ratio_delta"),
        })
    return make_data("expense_breakdown", numbers=numbers, categories=categories,
                     method=snapshot.benchmark.response.selected_method, contribution_totals_cover_all_categories=True, contribution_sign="customer expense ratio minus peer expense ratio")


def expense(snapshot: Snapshot, args: CategoryRequest) -> EvidenceData:
    attribution = snapshot.benchmark.attribution
    if attribution is None:
        return make_data("expense_details", available=False, category_id=args.category_id,
                         limitations=snapshot.benchmark.response.limitations)
    row = next((item for item in attribution.expenses if item.category_id == args.category_id), None)
    if row is None:
        return make_data("expense_details", available=False, category_id=args.category_id)
    return make_data(
        "expense_details", method=snapshot.benchmark.response.selected_method, category_id=row.category_id, category_name=row.display_name,
        expense_status=row.customer_status, expense_mean_sensitivity=row.reliability,
        limitations=snapshot.benchmark.response.limitations,
        numbers=metrics(
            customer_amount=(row.customer_amount, "GBP"), customer_ratio=(row.customer_ratio, "ratio"),
            peer_mean_ratio=(row.peer_mean_ratio, "ratio"), peer_median_ratio=(row.peer_median_ratio, "ratio"),
            peer_q1_ratio=(row.peer_first_quartile, "ratio"), peer_q3_ratio=(row.peer_third_quartile, "ratio"),
            peer_iqr_ratio=(row.peer_iqr, "ratio_delta"), contribution=(row.contribution, "ratio_delta"),
            relative_difference=(row.relative_difference, "ratio"), monetary_equivalent=(row.monetary_equivalent, "GBP"),
        ),
    )


def context(snapshot: Snapshot, _) -> EvidenceData:
    return snapshot.business_context


def limitations(snapshot: Snapshot, _) -> EvidenceData:
    row = snapshot.benchmark.response
    return make_data(
        "limitations", capability=row.capability, benchmark_available=snapshot.scope.benchmark_available,
        detailed_pnl_available=snapshot.detailed_pnl, manual_simulation_available=row.manual_simulation_available,
        reliability=row.reliability, limitations=row.limitations,
    )


def simulate(snapshot: Snapshot, args: ManualRequest) -> EvidenceData:
    return simulation_evidence(manual_simulation(snapshot.benchmark, args))


def simulate_at_benchmark(snapshot: Snapshot, args: CategoryRequest) -> EvidenceData:
    return simulation_evidence(benchmark_simulation(snapshot.benchmark, args))


def simulation_evidence(response) -> EvidenceData:
    result = response.result
    if result is None:
        return make_data("simulation", available=False, limitations=response.limitations)
    numbers = metrics(
        expense_reduction=(result.total_expense_reduction, "GBP"), original_ebitda=(result.original_ebitda, "GBP"),
        hypothetical_ebitda=(result.hypothetical_ebitda, "GBP"), original_margin=(result.original_margin, "ratio"),
        hypothetical_margin=(result.hypothetical_margin, "ratio"), margin_improvement=(result.margin_improvement, "ratio_delta"),
        remaining_gap=(result.remaining_signed_gap, "ratio_delta"),
    )
    for line in result.expenses:
        numbers.update({
            f"{line.category_id}.original_expense": metric(line.original_expense, "GBP"),
            f"{line.category_id}.hypothetical_expense": metric(line.hypothetical_expense, "GBP"),
            f"{line.category_id}.reduction_percentage": metric(line.reduction_percentage, "ratio"),
        })
    return make_data("simulation", numbers=numbers, scenario=response.scenario,
                     assumptions=list(SIMULATION_CAVEATS), backend_assumptions=response.assumptions.model_dump())


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type
    kind: EvidenceKind
    execute: Callable[..., EvidenceData]

    def definition(self, name: str) -> dict:
        return {
            "type": "function", "name": name, "description": self.description, "strict": True,
            "parameters": self.arguments.model_json_schema(),
        }


TOOLS = MappingProxyType({
    "get_financial_summary": Tool("Get verified customer turnover, EBITDA, margin and period.", StrictModel, "summary", summary),
    "get_peer_benchmark": Tool("Get the eligible aggregate peer benchmark, gap and reliability.", StrictModel, "benchmark", benchmark),
    "get_expense_breakdown": Tool("Get the available customer and peer expense ratios and signed contributions.", StrictModel, "expense_breakdown", breakdown),
    "get_expense_details": Tool(
        f"Get verified detail for one category. IDs: {', '.join(CATEGORIES)}.", CategoryRequest, "expense_details", expense,
    ),
    "get_business_context": Tool("Get period-relevant customer-confirmed or labelled synthetic context, including dated changes.", StrictModel, "context", context),
    "simulate_profitability": Tool(
        "Calculate a hypothetical scenario for observed expenses. reduction_percentage is a fraction from 0 to 1.",
        ManualRequest, "simulation", simulate,
    ),
    "simulate_benchmark_reference": Tool(
        "Compare an above-peer expense with the aggregate reference at unchanged turnover. Hypothetical only.",
        CategoryRequest, "simulation", simulate_at_benchmark,
    ),
    "get_methodology": Tool(
        "Read the definitions of attribution, sensitivity, benchmark eligibility and simulation.",
        StrictModel, "methodology", lambda _snapshot, _args: make_data(
            "methodology", contribution="Customer expense ratio minus peer mean expense ratio",
            gap="Peer EBITDA margin minus customer EBITDA margin",
            sensitivity="Movement of the statistic when flagged values are excluded for diagnostics",
            median="Margin reference only. Median comparisons never support additive expense attribution.",
            simulation="Hypothetical results hold turnover and other costs constant and exclude implementation and indirect effects.",
        ),
    ),
    "get_data_limitations": Tool("Get availability, capability and reliability limitations.", StrictModel, "limitations", limitations),
})
