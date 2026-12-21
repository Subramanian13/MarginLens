from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.ai.api import ai_router
from app.ai.harness import Agent, Trace
from app.ai.provider import Turn, Usage
from app.config import Settings
from app.observability.api import observability_router
from app.observability.models import RequestTrace
from app.observability.service import TraceStore, classify, latency, row_for_ai, summarize
from test_ai import answer, completed, loader


@pytest.mark.parametrize("status,reason,validation,expected", [
    ("limited", None, "passed", "supported_limitation"),
    ("refused", "model_refusal", "not_attempted", "refused"),
    ("unavailable", "ai_disabled", "not_attempted", "technical_failure"),
    ("unavailable", "provider_server_error", "not_attempted", "technical_failure"),
    ("unavailable", "semantic_reviewer_unavailable", "rejected", "technical_failure"),
    ("unavailable", "semantic_review_rejected", "rejected", "withheld"),
    ("unavailable", "invalid_structured_output", "rejected", "withheld"),
])
def test_outcomes_distinguish_limitations_refusals_failures_and_withheld(status, reason, validation, expected):
    assert classify(status, reason, validation)[0] == expected


def test_aggregates_use_request_and_usage_denominators_and_report_partial_pricing():
    settings = Settings(_env_file=None)
    start = datetime.now(UTC)
    good = Trace(settings.openai_model, duration_ms=1000, llm_requests=2, generation_rounds=1, initial_validation="passed",
                 validation="passed", correction_attempted=True, tool_outcomes=[("get_business_context", "unavailable")],
                 reviewer_verdicts=["fail", "pass"])
    for phase in ("generation", "review"):
        good.add_usage(Turn("completed", usage=Usage(100, 20, 25), model=settings.openai_model), settings.openai_model, phase)
    withheld = Trace(settings.openai_model, llm_requests=1, duration_ms=3000, initial_validation="rejected", validation="rejected",
                     failure_reason="numerical_claim_mismatch", correction_attempted=True,
                     tool_outcomes=[("unknown", "unknown_tool")])
    failure = Trace(settings.openai_model, llm_requests=1, duration_ms=5000, failure_reason="provider_server_error")
    rows = [row_for_ai(settings, uuid4(), start, "overview", "answered", good),
            row_for_ai(settings, uuid4(), start, "investigation", "unavailable", withheld),
            row_for_ai(settings, uuid4(), start, "expense", "unavailable", failure),
            RequestTrace(request_type="memory_confirm", memory_outcome="confirmed", tools=[])]
    result = summarize(rows)
    assert result["total_ai_requests"] == 3 and result["provider_calls"] == 4 and result["usage_reports"] == 2
    assert result["outcomes"] == {"answered": 1, "withheld": 1, "technical_failure": 1}
    assert result["initial_validation"] == {"numerator": 1, "denominator": 2, "value": .5}
    assert result["correction_rate"]["denominator"] == 3 and result["correction_recovery"]["value"] == .5
    assert result["p50_ms"] == 3000 and result["p95_ms"] == 4800
    assert (result["input_tokens"], result["cached_input_tokens"], result["output_tokens"]) == (200, 50, 40)
    assert Decimal(result["estimated_total_usd"]) == Decimal("0.000705")
    assert result["estimated_total_usd"] == result["estimated_per_completed_usd"]
    assert result["tools"][-1] == {"name": "unknown", "outcome": "unknown_tool", "count": 1}
    assert result["memory"] == [{"request_type": "memory_confirm", "outcome": "confirmed", "count": 1}]
    assert rows[0].review_stages == ["fail", "pass"]


def test_empty_aggregate_and_singleton_latency():
    data = summarize([])
    assert data["total_ai_requests"] == 0 and data["p50_ms"] is None and data["estimated_total_usd"] is None
    assert data["initial_validation"]["value"] is None and data["input_tokens"] is None
    assert latency([190], 95) == 190
    assert latency([100, 200], 50) == 150


@pytest.mark.parametrize("enabled,configured,supplied,status", [
    (False, "w" * 32, "w" * 32, 404), (True, "short", "short", 404), (True, "w" * 32, None, 401),
    (True, "w" * 32, "wrong", 401), (True, "w" * 32, "w" * 32, 200),
])
def test_developer_access_is_checked_on_backend(enabled, configured, supplied, status):
    fake_db = Mock()
    fake_db.scalars.return_value = iter([])
    app = FastAPI()
    app.include_router(observability_router(Settings(
        _env_file=None, observability_enabled=enabled, developer_access_token=configured,
    ), lambda: fake_db))
    headers = {"Authorization": f"Bearer {supplied}"} if supplied else {}
    result = TestClient(app).get("/api/v1/developer/requests", headers=headers)
    assert result.status_code == status
    if status == 200:
        assert result.headers["Cache-Control"] == "no-store"
        assert result.json()["metrics"]["total_ai_requests"] == 0
    else:
        fake_db.scalars.assert_not_called()


def test_trace_persistence_error_does_not_break_released_answer():
    settings = Settings(_env_file=None, ai_enabled=True, observability_enabled=True)
    sessions = Mock()
    sessions.begin.side_effect = OperationalError("private SQL text", {}, Exception())
    agent = Agent(settings, SimpleNamespace(respond=AsyncMock(return_value=completed(answer()))), loader)
    app = FastAPI()
    app.include_router(ai_router(agent, TraceStore(settings, sessions)))
    result = TestClient(app).post("/api/v1/demo/companies/SME-004/statements/SME-004-2026/ai/overview", json={})
    assert result.status_code == 200 and result.json()["status"] == "answered"
    sessions.begin.assert_called_once()
