from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.financial.taxonomy import CATEGORIES

from .service import BenchmarkResult
from .statistics import rounded

Reduction = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]
Scenario = Literal["manual", "benchmark_reference"]


class CategoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: str

    @field_validator("category_id")
    @classmethod
    def known_category(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("Unknown expense category")
        return value


class Adjustment(CategoryRequest):
    reduction_percentage: Reduction


class ManualRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    adjustments: list[Adjustment] = Field(min_length=1, max_length=len(CATEGORIES))

    @model_validator(mode="after")
    def unique_categories(self) -> Self:
        if len({row.category_id for row in self.adjustments}) != len(self.adjustments):
            raise ValueError("Duplicate expense category adjustments")
        return self


class SimulationLine(BaseModel):
    category_id: str
    original_expense: Decimal
    hypothetical_expense: Decimal
    expense_reduction: Decimal
    reduction_percentage: Decimal


class SimulationResult(BaseModel):
    expenses: list[SimulationLine]
    total_expense_reduction: Decimal
    original_ebitda: Decimal
    hypothetical_ebitda: Decimal
    original_margin: Decimal
    hypothetical_margin: Decimal
    margin_improvement: Decimal
    remaining_signed_gap: Decimal | None


class SimulationAssumptions(BaseModel):
    turnover_unchanged: Literal[True] = True
    other_expenses_unchanged: Literal[True] = True
    implementation_costs_included: Literal[False] = False
    indirect_financial_or_operational_effects_included: Literal[False] = False
    hypothetical: Literal[True] = True
    forecast: Literal[False] = False
    achievable_savings_guaranteed: Literal[False] = False


class SimulationResponse(BaseModel):
    statement_id: str
    scenario: Scenario
    availability: Literal["available", "unavailable"]
    limitations: list[str]
    assumptions: SimulationAssumptions = Field(default_factory=SimulationAssumptions)
    result: SimulationResult | None


def unavailable(benchmark: BenchmarkResult, scenario: Scenario, code: str) -> SimulationResponse:
    return SimulationResponse(
        statement_id=benchmark.response.statement_id, scenario=scenario,
        availability="unavailable", limitations=[code], result=None,
    )


def simulate(
    benchmark: BenchmarkResult, reductions: dict[str, Fraction], scenario: Scenario,
) -> SimulationResponse:
    record = benchmark.simulation_statement
    coverage = benchmark.diagnostics.customer_pnl
    if record is None or coverage is None:
        return unavailable(benchmark, scenario, "SIMULATION_REQUIRES_VERIFIED_CUSTOMER_PNL")
    if any(key not in coverage.reported_amounts for key in reductions):
        return unavailable(benchmark, scenario, "EXPENSE_AMOUNT_NOT_OBSERVED")

    lines = []
    for category_id, percentage in sorted(reductions.items()):
        if not 0 <= percentage <= 1:
            raise ValueError("Expense reduction must be between 0 and 1")
        current = coverage.reported_amounts[category_id]
        reduction = rounded(Fraction(current) * percentage, "0.01")
        lines.append(SimulationLine(
            category_id=category_id, original_expense=current, hypothetical_expense=current - reduction,
            expense_reduction=reduction, reduction_percentage=rounded(percentage),
        ))
    total = sum((line.expense_reduction for line in lines), Decimal("0.00"))
    hypothetical = record.reported_ebitda + total
    turnover = Fraction(record.turnover)
    new_margin = Fraction(hypothetical) / turnover
    gap = None if benchmark.peer_margin is None else rounded(benchmark.peer_margin - new_margin)
    return SimulationResponse(
        statement_id=record.statement_id, scenario=scenario, availability="available", limitations=[],
        result=SimulationResult(
            expenses=lines, total_expense_reduction=total, original_ebitda=record.reported_ebitda,
            hypothetical_ebitda=hypothetical, original_margin=rounded(Fraction(record.reported_ebitda) / turnover),
            hypothetical_margin=rounded(new_margin), margin_improvement=rounded(Fraction(total) / turnover),
            remaining_signed_gap=gap,
        ),
    )


def manual_simulation(benchmark: BenchmarkResult, request: ManualRequest) -> SimulationResponse:
    return simulate(benchmark, {
        row.category_id: Fraction(row.reduction_percentage) for row in request.adjustments
    }, "manual")


def benchmark_simulation(benchmark: BenchmarkResult, request: CategoryRequest) -> SimulationResponse:
    scenario = "benchmark_reference"
    if benchmark.attribution is None or benchmark.simulation_statement is None:
        return unavailable(benchmark, scenario, "BENCHMARK_REFERENCE_REQUIRES_FULL_ATTRIBUTION")
    coverage = benchmark.diagnostics.customer_pnl
    amount = coverage.reported_amounts.get(request.category_id)
    if amount is None:
        return unavailable(benchmark, scenario, "EXPENSE_RATIO_NOT_ABOVE_PEER")
    target = benchmark.attribution.peer_ratios[request.category_id] * Fraction(benchmark.simulation_statement.turnover)
    if Fraction(amount) <= target:
        return unavailable(benchmark, scenario, "EXPENSE_RATIO_NOT_ABOVE_PEER")
    percentage = (Fraction(amount) - target) / Fraction(amount)
    return simulate(benchmark, {request.category_id: percentage}, scenario)
