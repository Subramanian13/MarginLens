from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

from .attribution import AttributionTotals, ExpenseBenchmark, ExpenseFilter, ExpenseOrder, ranked_expenses
from .policy import BenchmarkPolicy
from .schemas import BenchmarkResponse
from .service import BenchmarkResult, get_benchmark
from .simulation import CategoryRequest, ManualRequest, SimulationResponse, benchmark_simulation, manual_simulation

PUBLIC_MINIMUM_PEERS = 20

RouteId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class AttributionResponse(BaseModel):
    benchmark: BenchmarkResponse
    attribution: AttributionTotals | None


class ExpenseBenchmarkResponse(BaseModel):
    benchmark: BenchmarkResponse
    expenses: list[ExpenseBenchmark] | None


def benchmark_router(
    get_session: Callable[[], Iterator[Session]], policy: BenchmarkPolicy,
) -> APIRouter:
    public_policy = policy.model_copy(update={"minimum_peers": max(policy.minimum_peers, PUBLIC_MINIMUM_PEERS)})
    router = APIRouter(
        prefix="/api/v1/demo/companies/{company_id}/statements/{statement_id}",
        tags=["demo financial analysis"],
        responses={
            404: {"description": "Demo company or statement not found"},
            503: {"description": "Database temporarily unavailable"},
        },
    )

    def analysis(
        company_id: RouteId, statement_id: RouteId, session: Session = Depends(get_session),
    ) -> BenchmarkResult:
        try:
            result = get_benchmark(session, company_id, statement_id, public_policy)
        except (OperationalError, TimeoutError):
            raise HTTPException(503, "Database temporarily unavailable") from None
        if result is None:
            raise HTTPException(404, "Demo company or statement not found")
        return result

    @router.get("/benchmark")
    def benchmark(result: BenchmarkResult = Depends(analysis)) -> BenchmarkResponse:
        return result.response

    @router.get("/attribution")
    def attribution(result: BenchmarkResult = Depends(analysis)) -> AttributionResponse:
        return AttributionResponse(
            benchmark=result.response, attribution=result.attribution.totals if result.attribution else None,
        )

    @router.get("/expenses")
    def expenses(
        sort: ExpenseOrder = "absolute", category_filter: ExpenseFilter = "all",
        result: BenchmarkResult = Depends(analysis),
    ) -> ExpenseBenchmarkResponse:
        rows = None
        if result.attribution:
            rows = ranked_expenses(result.attribution, result.response.customer_turnover, sort, category_filter)
        return ExpenseBenchmarkResponse(benchmark=result.response, expenses=rows)

    @router.post("/simulations/manual")
    def manual(request: ManualRequest, result: BenchmarkResult = Depends(analysis)) -> SimulationResponse:
        return manual_simulation(result, request)

    @router.post("/simulations/benchmark-reference")
    def benchmark_reference(request: CategoryRequest, result: BenchmarkResult = Depends(analysis)) -> SimulationResponse:
        return benchmark_simulation(result, request)

    return router
