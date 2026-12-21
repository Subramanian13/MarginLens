from collections.abc import Callable, Iterator
from datetime import datetime
from decimal import Decimal
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings

from .service import load_report


class TraceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_id: UUID
    started_at: datetime
    request_type: str
    company_id: str | None
    statement_id: str | None
    model: str | None
    reviewer_model: str | None
    outcome: str
    failure_category: str | None
    duration_ms: int
    generation_ms: int | None
    review_ms: int | None
    correction_ms: int | None
    tool_ms: int | None
    generation_rounds: int
    provider_calls: int
    usage_reports: int
    input_tokens: int | None
    cached_input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: Decimal | None
    cost_complete: bool
    initial_validation: str | None
    final_validation: str | None
    semantic_review: str | None
    review_stages: list[str]
    correction_outcome: str | None
    memory_outcome: str | None
    memory_items: int | None
    tools: list[dict[str, str]]


class Report(BaseModel):
    truncated: bool
    days: int
    metrics: dict
    requests: list[TraceView]


def observability_router(settings: Settings, get_session: Callable[[], Iterator[Session]]) -> APIRouter:
    bearer = HTTPBearer(auto_error=False)

    def authorized(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> None:
        token = settings.developer_access_token.get_secret_value() if settings.developer_access_token else ""
        if not settings.observability_enabled or len(token) < 32:
            raise HTTPException(404, "developer_view_unavailable")
        if credentials is None or not compare_digest(credentials.credentials.encode(), token.encode()):
            raise HTTPException(401, "developer_access_required", headers={"WWW-Authenticate": "Bearer"})

    router = APIRouter(
        prefix="/api/v1/developer", tags=["developer observability"], dependencies=[Depends(authorized)],
    )

    @router.get("/requests")
    def report(
        response: Response, days: Annotated[int, Query(ge=1, le=30)] = 7,
        outcome: Annotated[str | None, Query(max_length=32)] = None,
        request_type: Annotated[str | None, Query(max_length=32)] = None,
        model: Annotated[str | None, Query(max_length=120)] = None,
        session: Session = Depends(get_session),
    ) -> Report:
        response.headers["Cache-Control"] = "no-store"
        try:
            metrics, rows, truncated = load_report(session, days, outcome, request_type, model)
        except SQLAlchemyError:
            raise HTTPException(503, "developer_metrics_unavailable") from None
        return Report(truncated=truncated, days=days, metrics=metrics, requests=rows)

    return router
