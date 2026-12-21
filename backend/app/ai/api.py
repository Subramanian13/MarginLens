from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Path, Response

from app.observability.service import TraceStore

from .harness import Agent
from .schemas import AIAvailability, AIResponse, ConversationTurn, ExpenseRequest, Interaction, InvestigationRequest, OverviewRequest

RouteId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
SERVICE_UNAVAILABLE = {
    "ai_disabled", "provider_not_configured", "provider_connection_error", "provider_access_denied",
    "model_unavailable", "provider_rate_limited", "provider_quota_exhausted", "provider_server_error",
    "financial_data_unavailable",
}


def ai_router(agent: Agent, traces: TraceStore | None = None) -> APIRouter:
    router = APIRouter()
    scoped = APIRouter(
        prefix="/api/v1/demo/companies/{company_id}/statements/{statement_id}/ai",
        tags=["demo AI"],
        responses={
            404: {"model": AIResponse, "description": "Demo company or statement not found"},
            502: {"model": AIResponse, "description": "Supported model output unavailable"},
            503: {"model": AIResponse, "description": "AI service unavailable"},
            504: {"model": AIResponse, "description": "Overall execution deadline exceeded"},
        },
    )

    @router.get("/api/v1/demo/ai/availability")
    def availability() -> AIAvailability:
        return AIAvailability(status=(
            "disabled" if not agent.settings.ai_enabled else "available" if agent.provider else "unavailable"
        ))

    async def respond(
        response: Response, tasks: BackgroundTasks, interaction: Interaction, company_id: str, statement_id: str,
        question: str | None, category_id: str | None = None, history: list[ConversationTurn] | None = None,
    ) -> AIResponse:
        started = datetime.now(UTC)
        result, trace = await agent.run(interaction, company_id, statement_id, question, category_id, history=history or ())
        if traces:
            traces.enqueue_ai(tasks, request_id=result.request_id, started=started, kind=interaction.value,
                              status=result.status, trace=trace, company_id=company_id, statement_id=statement_id,
                              trusted=result.scope is not None)
        if result.status == "not_found":
            response.status_code = 404
        elif result.reason == "execution_timeout":
            response.status_code = 504
        elif result.reason in SERVICE_UNAVAILABLE:
            response.status_code = 503
        elif result.status == "unavailable":
            response.status_code = 502
        return result

    @scoped.post("/overview")
    async def overview(company_id: RouteId, statement_id: RouteId, request: OverviewRequest, response: Response, tasks: BackgroundTasks) -> AIResponse:
        return await respond(response, tasks, Interaction.OVERVIEW, company_id, statement_id, request.question)

    @scoped.post("/expense")
    async def expense(company_id: RouteId, statement_id: RouteId, request: ExpenseRequest, response: Response, tasks: BackgroundTasks) -> AIResponse:
        return await respond(response, tasks, Interaction.EXPENSE, company_id, statement_id, request.question, request.category_id)

    @scoped.post("/investigation")
    async def investigation(
        company_id: RouteId, statement_id: RouteId, request: InvestigationRequest, response: Response, tasks: BackgroundTasks,
    ) -> AIResponse:
        return await respond(response, tasks, Interaction.INVESTIGATION, company_id, statement_id, request.question,
                             request.category_id, request.history)

    router.include_router(scoped)
    return router
