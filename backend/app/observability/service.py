import logging
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.cost import usage_cost
from app.ai.harness import Trace
from app.config import Settings
from app.financial.demos import DEMO_ACCESS
from app.financial.service import find_demo_statement
from app.financial.models import BusinessContextProposal

from .models import RequestTrace

logger = logging.getLogger("marginlens.observability")
AI_TYPES = frozenset({"overview", "expense", "investigation", "memory_extraction"})
MEMORY_TYPES = frozenset({"memory_extraction", "memory_confirm", "memory_reject", "memory_correct", "memory_withdraw"})
OUTCOMES = ("answered", "supported_limitation", "refused", "withheld", "technical_failure", "memory_completed", "memory_conflict")
SAMPLE_LIMIT = 5000
RETENTION_DAYS = 30


def classify(status: str, reason: str | None, validation: str) -> tuple[str, str | None]:
    if status in {"answered", "limited", "refused"}:
        return ("supported_limitation" if status == "limited" else status), None
    if reason in {"execution_timeout", "extraction_timeout"}:
        return "technical_failure", "timeout"
    if reason in {"ai_disabled", "provider_not_configured"}:
        return "technical_failure", "ai_unavailable"
    if reason in {"semantic_reviewer_unavailable", "provider_response_failed", "model_unavailable"} or (
        reason and reason.startswith("provider_")
    ):
        return "technical_failure", "provider_or_reviewer"
    if reason in {"demo_statement_not_found", "company_not_found", "statement_not_found"}:
        return "technical_failure", "scope_unavailable"
    if reason in {"financial_data_unavailable", "memory_unavailable"}:
        return "technical_failure", "data_unavailable"
    if reason in {"semantic_permission_violation", "foreign_record_reference", "restricted_generated_instruction"}:
        return "withheld", "permission"
    if reason == "semantic_review_rejected":
        return "withheld", "semantic_review"
    if validation == "rejected" or reason in {"invalid_extraction_schema", "invalid_structured_output"}:
        return "withheld", "validation"
    if reason in {"tool_call_limit", "tool_round_limit", "input_token_limit", "output_token_limit", "evaluation_budget_limit"}:
        return "technical_failure", "execution_limit"
    return "technical_failure", "execution"


def row_for_ai(settings: Settings, request_id: UUID, started: datetime, kind: str, status: str, trace: Trace) -> RequestTrace:
    outcome, failure = classify(status, trace.failure_reason, trace.validation)
    review = trace.reviewer_verdicts[-1] if trace.reviewer_verdicts else (
        "bypassed" if trace.review_required is False else "not_reached"
    )
    return RequestTrace(
        request_id=request_id, started_at=started, request_type=kind, outcome=outcome, failure_category=failure,
        model=settings.openai_model, reviewer_model=settings.ai_reviewer_model,
        duration_ms=trace.duration_ms, generation_ms=trace.generation_ms if trace.generation_rounds else None,
        review_ms=trace.review_ms if trace.reviewer_verdicts else None,
        correction_ms=trace.correction_ms if trace.correction_attempted else None,
        tool_ms=trace.tool_duration_ms if trace.tool_rounds else None,
        provider_calls=trace.llm_requests, generation_rounds=trace.generation_rounds, usage_reports=trace.usage_reports,
        input_tokens=trace.input_tokens if trace.usage_reports else None,
        cached_input_tokens=trace.cached_input_tokens if trace.usage_reports else None,
        output_tokens=trace.output_tokens if trace.usage_reports else None,
        estimated_cost_usd=Decimal(trace.estimated_cost_usd) if trace.estimated_cost_usd is not None else None,
        cost_complete=bool(trace.llm_requests) and trace.llm_requests == trace.usage_reports
            and all(call["estimated_cost_usd"] is not None for call in trace.calls_by_phase),
        initial_validation=trace.initial_validation, final_validation=trace.validation, semantic_review=review, review_stages=list(trace.reviewer_verdicts),
        correction_outcome=("recovered" if outcome in {"answered", "supported_limitation"} else "not_recovered")
            if trace.correction_attempted else None,
        tools=[{"name": name, "outcome": result} for name, result in trace.tool_outcomes],
    )


class TraceStore:
    def __init__(self, settings: Settings, sessions: sessionmaker):
        self.settings = settings
        self.sessions = sessions

    def enqueue_ai(self, tasks: BackgroundTasks, **values) -> None:
        if self.settings.observability_enabled:
            # Background callbacks get only a typed projection and never the request/response body.
            tasks.add_task(self.persist_ai, **values)

    def persist_ai(self, *, request_id, started, kind, status, trace, company_id, statement_id, trusted) -> None:
        self.safe_write(lambda: row_for_ai(self.settings, request_id, started, kind, status, trace),
                        company_id, statement_id, trusted)

    def enqueue_memory(self, tasks: BackgroundTasks, **values) -> None:
        if self.settings.observability_enabled:
            tasks.add_task(self.persist_memory, **values)

    def persist_memory(self, *, started, kind, company_id, statement_id=None, status, items=None,
                       failure=None, trace=None, duration_ms=0, proposal_ids=()) -> None:
        def projection():
            usage = trace.usage if trace else None
            cost = usage_cost(trace.model, usage) if usage else None
            reject = failure and failure < 500
            outcome, category = classify("unavailable", trace.reason if trace else None, "not_attempted")
            if reject:
                outcome, category = "memory_conflict", "scope_unavailable" if failure == 404 else "memory_conflict"
            elif failure:
                category = "data_unavailable"
            elif status != "unavailable":
                outcome, category = "memory_completed", None
            validation = ("passed" if trace and outcome == "memory_completed" else
                          "rejected" if trace and trace.reason == "invalid_extraction_schema" else None)
            return RequestTrace(
                request_id=UUID(trace.request_id) if trace and trace.request_id else uuid4(),
                started_at=started, request_type=kind, model=self.settings.openai_model if kind == "memory_extraction" else None,
                outcome=outcome, failure_category=category, duration_ms=trace.duration_ms if trace else duration_ms,
                provider_calls=trace.calls if trace else 0, generation_rounds=trace.calls if trace else 0,
                usage_reports=int(usage is not None), input_tokens=usage.input_tokens if usage else None,
                output_tokens=usage.output_tokens if usage else None, cached_input_tokens=usage.cached_input_tokens if usage else None,
                estimated_cost_usd=cost, cost_complete=cost is not None, initial_validation=validation,
                final_validation=validation, memory_outcome=status, memory_items=items, tools=[], review_stages=[],
            )

        self.safe_write(projection, company_id, statement_id, False, proposal_ids)

    def safe_write(self, project, company_id: str, statement_id: str | None, trusted: bool, proposal_ids=()) -> None:
        try:
            row = project()
            with self.sessions.begin() as session:
                if company_id in DEMO_ACCESS:
                    row.company_id = company_id
                    if proposal_ids:
                        originating = set(session.scalars(select(BusinessContextProposal.statement_id).where(
                            BusinessContextProposal.company_id == company_id,
                            BusinessContextProposal.proposal_id.in_(proposal_ids),
                        )))
                        if len(originating) == 1:
                            statement_id = originating.pop()
                    if trusted or (statement_id and find_demo_statement(session, company_id, statement_id) is not None):
                        row.statement_id = statement_id
                session.add(row)
        except Exception as error:
            # Failure isolation includes projection errors. Never include exception payloads or SQL text.
            logger.warning("Trace persistence failed (%s)", type(error).__name__)


def latency(values: list[int], percentile: int) -> int | None:
    if not values:
        return None
    values = sorted(values)
    low, remainder = divmod((len(values) - 1) * percentile, 100)
    return round(values[low] + (values[min(low + 1, len(values) - 1)] - values[low]) * remainder / 100)


def rate(numerator: int, denominator: int) -> dict:
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def summarize(rows: list[RequestTrace]) -> dict:
    ai = [row for row in rows if row.request_type in AI_TYPES]
    outcomes = Counter(row.outcome for row in ai)
    evaluated = [row for row in ai if row.initial_validation in {"passed", "rejected"}]
    corrections = [row for row in ai if row.correction_outcome]
    costs = [row.estimated_cost_usd for row in ai if row.estimated_cost_usd is not None]
    completed = [row for row in ai if row.outcome in {"answered", "supported_limitation", "refused", "memory_completed"}]
    priced = [row.estimated_cost_usd for row in completed if row.cost_complete and row.estimated_cost_usd is not None]
    tools = Counter((tool["name"], tool["outcome"]) for row in ai for tool in row.tools)
    memory = Counter((row.request_type, row.memory_outcome) for row in rows if row.memory_outcome)
    return {
        "total_ai_requests": len(ai), "provider_calls": sum(row.provider_calls for row in ai),
        "usage_reports": sum(row.usage_reports for row in ai),
        "outcomes": dict(outcomes),
        "initial_validation": rate(sum(row.initial_validation == "passed" for row in evaluated), len(evaluated)),
        "correction_rate": rate(len(corrections), len(ai)),
        "correction_recovery": rate(sum(row.correction_outcome == "recovered" for row in corrections), len(corrections)),
        "semantic_review": dict(Counter(row.semantic_review for row in ai if row.semantic_review)),
        "p50_ms": latency([row.duration_ms for row in ai], 50), "p95_ms": latency([row.duration_ms for row in ai], 95),
        "input_tokens": sum((row.input_tokens or 0) for row in ai) if any(row.input_tokens is not None for row in ai) else None,
        "cached_input_tokens": sum((row.cached_input_tokens or 0) for row in ai) if any(row.cached_input_tokens is not None for row in ai) else None,
        "output_tokens": sum((row.output_tokens or 0) for row in ai) if any(row.output_tokens is not None for row in ai) else None,
        "estimated_total_usd": str(sum(costs)) if costs else None,
        "estimated_per_completed_usd": str(sum(priced) / len(priced)) if priced else None,
        "priced_completed_requests": len(priced), "completed_requests": len(completed),
        "tools": [{"name": name, "outcome": result, "count": count} for (name, result), count in sorted(tools.items())],
        "memory": [{"request_type": kind, "outcome": result, "count": count} for (kind, result), count in sorted(memory.items())],
    }


def load_report(session: Session, days: int, outcome: str | None, kind: str | None, model: str | None):
    base = select(RequestTrace).where(RequestTrace.started_at >= datetime.now(UTC) - timedelta(days=days))
    if outcome:
        base = base.where(RequestTrace.outcome == outcome)
    if kind:
        base = base.where(RequestTrace.request_type == kind)
    if model:
        base = base.where(RequestTrace.model == model)
    rows = list(session.scalars(base.order_by(RequestTrace.started_at.desc(), RequestTrace.request_id.desc()).limit(SAMPLE_LIMIT + 1)))
    return summarize(rows[:SAMPLE_LIMIT]), rows[:50], len(rows) > SAMPLE_LIMIT
