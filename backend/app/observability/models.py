from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import DateTime, Index, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RequestTrace(Base):
    __tablename__ = "request_traces"
    __table_args__ = (Index("ix_request_traces_started_at", "started_at"),)

    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    request_type: Mapped[str] = mapped_column(String(32))
    company_id: Mapped[str | None] = mapped_column(String(64))
    statement_id: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(120))
    reviewer_model: Mapped[str | None] = mapped_column(String(120))
    outcome: Mapped[str] = mapped_column(String(32))
    failure_category: Mapped[str | None] = mapped_column(String(80))
    duration_ms: Mapped[int]
    generation_ms: Mapped[int | None]
    review_ms: Mapped[int | None]
    correction_ms: Mapped[int | None]
    tool_ms: Mapped[int | None]
    generation_rounds: Mapped[int]
    provider_calls: Mapped[int]
    usage_reports: Mapped[int]
    input_tokens: Mapped[int | None]
    cached_input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(16, 8))
    cost_complete: Mapped[bool]
    initial_validation: Mapped[str | None] = mapped_column(String(20))
    final_validation: Mapped[str | None] = mapped_column(String(20))
    semantic_review: Mapped[str | None] = mapped_column(String(24))
    review_stages: Mapped[list[str]] = mapped_column(JSONB)
    correction_outcome: Mapped[str | None] = mapped_column(String(20))
    memory_outcome: Mapped[str | None] = mapped_column(String(32))
    memory_items: Mapped[int | None]
    tools: Mapped[list[dict]] = mapped_column(JSONB)
