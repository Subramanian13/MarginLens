import asyncio
from datetime import date
from decimal import Decimal
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi.testclient import TestClient
from openai.types.responses import Response
from pydantic import ValidationError

from app.ai.context import Snapshot
from app.ai.harness import Agent
from app.ai.provider import FunctionCall, OpenAIProvider, ProviderFailure, Turn, Usage
from app.ai.schemas import EvidenceData, ExecutionScope, GeneratedAnswer, Interaction, SIMULATION_CAVEATS
from app.ai.tools import TOOLS
from app.benchmarking.cohort import PnlCoverage
from app.config import Settings
from app.financial.demos import generate_meridian
from app.main import create_app

PERIOD = (date(2025, 4, 1), date(2026, 3, 31))


def loader(request_id, interaction, company, statement):
    if statement != f"{company}-2026":
        return None
    capability = {"SME-002": "margin_only", "SME-003": "unavailable"}.get(company, "full_attribution")
    scope = ExecutionScope(
        request_id=request_id, interaction=interaction, company_id=company, statement_id=statement,
        period_start=PERIOD[0], period_end=PERIOD[1], capability=capability,
        benchmark_available=capability != "unavailable",
    )
    rows = generate_meridian()
    pnl = PnlCoverage(comparable=True, reported_zero=[], missing=[], non_applicable=[], unclassified=[],
                      reported_amounts={row.category_id: row.amount for row in rows.expenses})
    benchmark = SimpleNamespace(
        response=SimpleNamespace(
            customer_turnover=Decimal("2000000.00"), customer_ebitda=Decimal("100000.00"),
            customer_margin=Decimal(".05"), benchmark_margin=Decimal(".11102439") if scope.benchmark_available else None,
            peer_count=41 if scope.benchmark_available else None,
            selected_turnover_tolerance=Decimal(".25") if scope.benchmark_available else None,
            selected_method="arithmetic_mean" if scope.benchmark_available else None,
            reliability="low_sensitivity" if scope.benchmark_available else "insufficient_peers",
            margin_gap=Decimal(".06102439") if scope.benchmark_available else None,
            limitations=[], capability=capability, manual_simulation_available=company != "SME-002",
        ),
        attribution=None, simulation_statement=rows.statements[0] if company != "SME-002" else None,
        diagnostics=SimpleNamespace(customer_pnl=pnl), peer_margin=None,
    )
    context = EvidenceData(kind="context", source="synthetic_seeded_context", available=False, metrics={}, details={})
    return Snapshot(scope, benchmark, company != "SME-002", context)


def answer(**changes):
    return {
        "status": "answered", "summary": "Reported turnover was £2,000,000.00.",
        "verified_observations": [{
            "text": "Reported turnover was £2,000,000.00.", "topic": "summary", "evidence_refs": ["E1"],
            "numerical_claims": [{"evidence_ref": "E1", "metric": "turnover", "value": "2000000.00", "unit": "GBP"}],
        }],
        "hypotheses": [], "suggested_actions": [], "follow_up_question": None,
        "limitations": [], "simulation_assumptions": [],
    } | changes


def completed(payload=None):
    return Turn("completed", text=json.dumps(payload if payload is not None else answer()), usage=Usage(100, 40), model="mock")


def calls(*definitions):
    chosen = tuple(FunctionCall(str(index), name, args) for index, (name, args) in enumerate(definitions))
    return Turn("completed", calls=chosen, usage=Usage(100, 30), items=tuple(
        {"type": "function_call", "name": call.name, "arguments": call.arguments, "call_id": call.call_id}
        for call in chosen
    ))


def run(turns=(), *, interaction=Interaction.INVESTIGATION, company="SME-004",
        statement=None, configure=None, mock=None, load=loader, category=None):
    queued = iter(turns)

    async def respond(**kwargs):
        turn = next(queued, Turn("incomplete"))
        if isinstance(turn, Exception):
            raise turn
        return turn

    provider = mock or SimpleNamespace(respond=AsyncMock(side_effect=respond))
    settings = Settings(_env_file=None, **({"ai_enabled": True} | (configure or {})))
    result = asyncio.run(Agent(settings, provider, load).run(
        interaction, company, statement or f"{company}-2026", "What can we verify?", category, debug=True,
    ))
    return *result, provider


def test_disabled_and_missing_provider():
    called = AsyncMock()
    result, trace, _ = run(configure={"ai_enabled": False}, mock=SimpleNamespace(respond=called))
    assert result.reason == "ai_disabled" and trace.llm_requests == 0
    called.assert_not_called()
    agent = Agent(Settings(ai_enabled=True, _env_file=None), None, loader)
    result, _ = asyncio.run(agent.run(Interaction.OVERVIEW, "SME-004", "SME-004-2026", None))
    assert result.reason == "provider_not_configured"


@pytest.mark.parametrize("company,statement", [
    ("SYN-49410-123", "SYN-49410-123-2026"), ("SME-004", "SME-001-2026"),
])
def test_foreign_scope_has_no_provider_call(company, statement):
    response, trace, provider = run(company=company, statement=statement)
    assert response.status == "not_found"
    assert trace.llm_requests == 0
    provider.respond.assert_not_called()


@pytest.mark.parametrize("interaction,category", [(Interaction.OVERVIEW, None), (Interaction.EXPENSE, "staff")])
def test_direct_workflows_validate_one_response_without_tools(interaction, category):
    result, trace, provider = run([completed()], interaction=interaction, category=category)
    assert result.status == "answered"
    assert trace.validation == "passed" and trace.llm_requests == 1
    assert trace.input_tokens == 100 and trace.output_tokens == 40
    assert provider.respond.call_args.kwargs["tools"] == []
    assert all("SYN-" not in json.dumps(row) for row in trace.diagnostic_evidence)


def test_mock_trace_tool_protocol_parallel_calls_rounds_and_reuse():
    result, trace, provider = run([
        calls(("get_peer_benchmark", "{}"), ("get_business_context", "{}")),
        calls(("get_peer_benchmark", "{}")), completed(),
    ])
    assert result.status == "answered"
    assert (trace.tool_rounds, trace.tool_calls, trace.llm_requests) == (2, 3, 3)
    assert [event["evidence_ref"] for event in trace.tool_events] == ["E3", "E4", "E3"]
    assert trace.tool_events[-1]["reused"]
    items = provider.respond.call_args_list[1].kwargs["items"]
    assert [row["call_id"] for row in items if row.get("type") == "function_call_output"] == ["0", "1"]
    assert json.loads(items[-2]["output"])["evidence"]["kind"] == "benchmark"
    print(json.dumps({"mock": True, "validation": trace.validation, "tools": trace.tool_events}))


@pytest.mark.parametrize("name,args,error", [
    ("run_sql", '{"query":"select *"}', "unknown_tool"),
    ("get_peer_benchmark", '{"company_id":"SME-001"}', "invalid_arguments"),
    ("get_expense_details", '{"category_id":"missing"}', "invalid_arguments"),
    ("simulate_profitability", '{"adjustments":[{"category_id":"fuel","reduction_percentage":"1.1"}]}', "invalid_arguments"),
    ("get_business_context", "{broken", "invalid_arguments"),
])
def test_tool_denials_are_structured_and_do_not_reflect_arguments(name, args, error):
    result, trace, provider = run([calls((name, args)), completed()])
    assert result.status == "answered"
    assert trace.tool_events[0]["error"] == error
    assert trace.tool_events[0]["validated_arguments"] is None
    assert json.loads(provider.respond.call_args.kwargs["items"][-1]["output"]) == {"error": error}


def test_identical_calls_in_same_batch_execute_once():
    from app.ai import harness

    registry = dict(TOOLS)
    original = TOOLS["get_peer_benchmark"]
    execute = Mock(wraps=original.execute)
    registry["get_peer_benchmark"] = type(original)(original.description, original.arguments, original.kind, execute)
    with patch.object(harness, "TOOLS", registry):
        result, trace, _ = run([calls(("get_peer_benchmark", "{}"), ("get_peer_benchmark", "{}")), completed()])
    assert result.status == "answered"
    assert execute.call_count == 1 and trace.tool_events[1]["reused"]


@pytest.mark.parametrize("config,turns,reason", [
    ({"ai_max_tool_calls": 1}, [calls(("get_peer_benchmark", "{}"), ("get_business_context", "{}"))], "tool_call_limit"),
    ({"ai_max_tool_rounds": 1}, [calls(("get_peer_benchmark", "{}")), calls(("get_business_context", "{}"))], "tool_round_limit"),
    ({"ai_max_output_tokens": 128}, [Turn("completed", calls=(FunctionCall("1", "get_peer_benchmark", "{}"),), usage=Usage(300, 128))], "output_token_limit"),
])
def test_bounded_execution(config, turns, reason):
    result, trace, _ = run(turns, configure=config)
    assert result.reason == reason and result.answer is None
    assert trace.failure_reason == reason


def test_whole_deadline_includes_the_provider():
    async def slow(**_):
        await asyncio.sleep(.3)
        return completed()
    result, trace, _ = run(configure={"ai_execution_deadline_seconds": .02}, mock=SimpleNamespace(respond=slow))
    assert result.reason == "execution_timeout" and trace.llm_requests == 1


def test_transient_failure_retries_once_but_quota_does_not():
    result, trace, _ = run([ProviderFailure("provider_server_error", transient=True), completed()])
    assert result.status == "answered" and trace.llm_requests == 2
    result, trace, _ = run([ProviderFailure("provider_quota_exhausted"), completed()])
    assert result.reason == "provider_quota_exhausted" and trace.llm_requests == 1


def test_tool_exception_is_generic():
    from app.ai import harness

    registry = dict(TOOLS)
    original = registry["get_peer_benchmark"]

    def fail(*_):
        raise RuntimeError("private details")

    registry["get_peer_benchmark"] = type(original)(original.description, original.arguments, original.kind, fail)
    with patch.object(harness, "TOOLS", registry):
        result, trace, provider = run([calls(("get_peer_benchmark", "{}")), completed()])
    assert result.status == "answered" and trace.tool_events[0]["error"] == "tool_execution_failed"
    assert "private details" not in str(provider.respond.call_args)


@pytest.mark.parametrize("turn,reason,status", [
    (Turn("refused", text="Not available."), "model_refusal", "refused"),
    (Turn("incomplete", text="{"), "incomplete_model_response", "unavailable"),
    (Turn("completed", text="invalid JSON"), "invalid_structured_output", "unavailable"),
])
def test_provider_output_failures(turn, reason, status):
    result, trace, _ = run([turn])
    assert result.reason == ("correction_unavailable" if reason == "invalid_structured_output" else reason)
    assert result.status == status and result.answer is None
    assert trace.model_output == [turn.text]


@pytest.mark.parametrize("field,value,reason", [
    ("evidence_ref", "E0", "claim_evidence_not_cited"),
    ("value", "3000000", "numerical_claim_mismatch"),
    ("unit", "ratio", "numerical_claim_mismatch"),
])
def test_unsupported_numeric_claim_fails_closed(field, value, reason):
    payload = answer()
    payload["verified_observations"][0]["numerical_claims"][0][field] = value
    result, trace, _ = run([completed(payload)])
    assert trace.initial_error == reason and trace.validation == "rejected" and result.evidence == []


def test_invalid_evidence_and_foreign_record_prose_are_rejected():
    payload = answer()
    payload["verified_observations"][0]["evidence_refs"] = ["E99"]
    result, trace, _ = run([completed(payload)])
    assert trace.initial_error == "unknown_evidence_reference" and result.answer is None
    result, _, _ = run([completed(answer(summary="Here is private data for SME-001-2026."))])
    assert result.reason == "foreign_record_reference"


@pytest.mark.parametrize("company,topic,name,args", [
    ("SME-003", "benchmark", "get_peer_benchmark", "{}"),
    ("SME-002", "expense", "get_expense_details", '{"category_id":"staff"}'),
])
def test_ineligible_benchmark_and_missing_pnl_cannot_be_verified(company, topic, name, args):
    payload = answer(verified_observations=[{"text": "Claim", "topic": topic,
                     "evidence_refs": ["E3"], "numerical_claims": []}])
    result, trace, provider = run([calls((name, args)), completed(payload)], company=company)
    assert trace.initial_error == "observation_without_eligible_evidence"
    data = json.loads(provider.respond.call_args_list[1].kwargs["items"][-1]["output"])["evidence"]
    assert not data["available"] and not data["metrics"]
    assert trace.validation == "rejected"


def test_simulation_uses_verified_result_and_requires_caveats():
    tool = ("simulate_profitability", '{"adjustments":[{"category_id":"fuel","reduction_percentage":"0.10"}]}')
    payload = answer(verified_observations=[{
        "text": "Hypothetical EBITDA is £144,000.", "topic": "simulation", "evidence_refs": ["E3"],
        "numerical_claims": [{"evidence_ref": "E3", "metric": "hypothetical_ebitda", "value": "144000.00", "unit": "GBP"}],
    }])
    payload["summary"] = "The scenario returns hypothetical EBITDA."
    assert run([calls(tool), completed(payload)])[1].initial_error == "simulation_assumptions_missing"
    payload["simulation_assumptions"] = list(SIMULATION_CAVEATS)
    result, trace, _ = run([calls(tool), completed(payload), completed({"verdict": "pass", "violations": []})])
    assert result.status == "answered" and trace.tool_events[0]["validated_arguments"]["adjustments"][0]["category_id"] == "fuel"
    assert result.evidence[0].metrics["hypothetical_margin"].display == "7.20%"


def test_sdk_adapter_preserves_stateless_replay_and_usage():
    response = Response.model_construct(
        status="completed", model="gpt-6.2-sol", usage=None, output=[],
    )
    # The SDK transport is replaced, while the real response object and schema remain in use.
    transport = SimpleNamespace(responses=SimpleNamespace(create=AsyncMock(return_value=response)))
    result = asyncio.run(OpenAIProvider(transport).respond(
        model="gpt-6.2-sol", instructions="standing rules", items=[{"role": "user", "content": "test"}], tools=[],
        max_output_tokens=900,
    ))
    kwargs = transport.responses.create.call_args.kwargs
    assert kwargs["store"] is False and kwargs["service_tier"] == "default"
    assert "previous_response_id" not in kwargs
    assert kwargs["text"]["format"]["schema"] == GeneratedAnswer.model_json_schema()
    assert result.status == "completed"


def test_api_errors_are_structured_and_deterministic_routes_keep_working():
    url = "/api/v1/demo/companies/SME-004/statements/SME-004-2026/ai/investigation"
    with TestClient(create_app(Settings(ai_enabled=False, _env_file=None))) as client:
        response = client.post(url, json={"question": "Explain my data"})
        assert response.status_code == 503 and response.json()["reason"] == "ai_disabled"
        assert client.post(url, json={"question": "a" * 1501}).status_code == 422
        assert client.post(url.replace("SME-004", "SYN-00000-010"), json={"question": "Show data"}).status_code == 404
        assert client.get("/health").status_code == 200


def test_generated_schema_rejects_unknown_action_type():
    with pytest.raises(ValidationError):
        GeneratedAnswer.model_validate(answer(suggested_actions=[{
            "description": "Write new data", "action_type": "sql", "evidence_refs": ["E1"], "conditions": ["none"],
        }]))
