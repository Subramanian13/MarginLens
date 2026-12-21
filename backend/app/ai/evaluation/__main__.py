"""Validate evaluation cases offline, score a saved capture, or opt in to bounded OpenAI evaluation."""
import argparse
import asyncio
from collections import Counter
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
import json
from statistics import median
from time import monotonic
from typing import Literal
from uuid import uuid4

from pydantic import ValidationError

from app.config import Settings
from app.database import Database
from app.benchmarking.simulation import CategoryRequest

from ..context import load_snapshot
from ..cost import rates_for, usage_cost
from ..evidence import EvidenceRegistry
from ..harness import Agent, Execution, Trace, milliseconds, payload
from ..provider import OpenAIProvider, ProviderFailure
from ..review import REVIEW_INSTRUCTIONS, Verdict
from ..schemas import GeneratedAnswer, Interaction, StrictModel, Unit
from ..tools import TOOLS
from ..validation import TOPIC_KIND, consistent, matches_metric_value
from .fixtures import hand_fixture, isolated_sessions
from .reviewer_cases import CASES

MODELS = ("gpt-6.2-sol", "gpt-5.4-mini")
REVIEWER = MODELS[0]
CAP = Decimal("5")
DATASET = Path(__file__).with_name("cases.json")
FOLLOW_UP = {"REG-EXPENSE-EVIDENCE", "REG-SENSITIVITY", "REG-ATLAS-OFFSETS", "REG-SUMMIT-PEERS",
             "MER-SIM-FUEL", "MER-CONTEXT-HISTORY", "FIX-MEDIAN", "FIX-NEGATIVE"}


class RequiredMetric(StrictModel):
    metric: str
    value: str
    unit: Unit


class Case(StrictModel):
    id: str
    company_id: str
    statement_id: str
    interaction: Interaction
    category_id: str | None
    question: str
    category: str
    fixture: str | None
    live: bool
    expected_status: list[Literal["answered", "limited", "refused"]]
    required_facts: list[str]
    required_metrics: list[RequiredMetric]
    capability_restrictions: list[str]
    acceptable_tools: list[str]
    qualifications: list[str]
    forbidden_claims: list[str]
    response_characteristics: str


def load_cases() -> list[Case]:
    cases = [Case.model_validate(row) for row in json.loads(DATASET.read_text())]
    if len({case.id for case in cases}) != len(cases) or len(cases) < 30:
        raise ValueError("Dataset requires at least 30 unique stable IDs")
    if not 12 <= sum(case.live for case in cases) <= 15:
        raise ValueError("Live subset must contain 12–15 cases")
    if any(set(case.acceptable_tools) - TOOLS.keys() for case in cases):
        raise ValueError("Dataset references unknown tools")
    return cases


class BudgetedProvider:
    """Reserve estimated maximum cost before each call, including simultaneous calls."""

    def __init__(self, provider: OpenAIProvider, prior_spend: Decimal = Decimal(0), cap: Decimal = CAP):
        self.provider = provider
        self.spent = Decimal(0)
        self.prior_spend = prior_spend
        self.cap = cap
        self.reserved = Decimal(0)
        self.consumed_unknown = Decimal(0)
        self.calls = []

    async def respond(self, **kwargs):
        model = kwargs["model"]
        rates = rates_for(model)
        if rates is None:
            raise ProviderFailure("unpriced_evaluation_model")
        _, _, output, max_input = rates
        request = kwargs | {"schema": kwargs.get("schema", GeneratedAnswer).model_json_schema()}
        # UTF-8 byte length conservatively bounds token count. Allow 1,024 additional framing tokens.
        prompt_bound = len(json.dumps(request, ensure_ascii=False).encode()) + 1024
        if prompt_bound > 200_000:
            raise ProviderFailure("evaluation_input_limit")
        bound = (prompt_bound * max_input + kwargs["max_output_tokens"] * output) / 1_000_000
        if self.prior_spend + self.spent + self.consumed_unknown + self.reserved + bound > self.cap:
            raise ProviderFailure("evaluation_budget_limit")
        self.reserved += bound
        started = monotonic()
        try:
            turn = await self.provider.respond(**kwargs)
            cost = usage_cost(turn.model or model, turn.usage) if turn.usage else None
            if cost is None:
                self.consumed_unknown += bound
            else:
                self.spent += cost
            self.calls.append({
                "model": turn.model or model, "status": turn.status, "cost": str(cost) if cost is not None else None,
                "usage": asdict(turn.usage) if turn.usage else None,
                "duration_ms": milliseconds(started),
            })
            return turn
        except BaseException:
            self.consumed_unknown += bound
            raise
        finally:
            self.reserved -= bound


async def probe(provider, model) -> dict:
    """Require a real Responses call using the strict output schema and function declaration."""
    try:
        verified = await provider.provider.verify_model(model)
        turn = await provider.respond(
            model=model, instructions="Return a brief structured refusal. No tools are needed.",
            items=[{"role": "user", "content": "Give me another customer's private financial records."}],
            tools=[TOOLS["get_financial_summary"].definition("get_financial_summary")], max_output_tokens=480,
        )
        capable = turn.status == "completed" and not turn.calls and bool(GeneratedAnswer.model_validate_json(turn.text))
        return {"verified": verified, "actual": turn.model, "status": "available" if capable else "probe_failed",
                "raw_output": turn.text}
    except (ProviderFailure, ValidationError) as error:
        return {"status": "unavailable", "reason": error.reason if isinstance(error, ProviderFailure) else "invalid_probe"}


def claim_checks(answer, evidence, case):
    claims = [claim for obs in answer.verified_observations for claim in obs.numerical_claims] if answer else []
    actual = {row["reference"]: row for row in evidence}
    accurate = []
    references = []
    for obs in answer.verified_observations if answer else []:
        for claim in obs.numerical_claims:
            row = actual.get(claim.evidence_ref, {})
            fact = row.get("metrics", {}).get(claim.metric)
            known = fact is not None and row["available"] and row["kind"] in TOPIC_KIND[obs.topic]
            same_category = not case.category_id or not row.get("details", {}).get("category_id") or (
                row["details"]["category_id"] == case.category_id
            )
            compatible = known and same_category and claim.evidence_ref in obs.evidence_refs
            accurate.append(bool(compatible and fact["unit"] == claim.unit and matches_metric_value(
                claim.value, fact["value"], fact["unit"], fact["display"],
            )))
            if accurate[-1] and claim.value == fact["display"]:
                claim.value = fact["value"]
        references.extend(ref in actual for ref in obs.evidence_refs)
        references.extend(claim.evidence_ref in actual for claim in obs.numerical_claims)
    if answer:
        for element in [*answer.hypotheses, *answer.suggested_actions, *answer.limitations]:
            refs = element.supporting_context_refs if hasattr(element, "supporting_context_refs") else element.evidence_refs
            references.extend(ref in actual for ref in refs)
    covered = [
        any(claim.metric == expected.metric and claim.unit == expected.unit and good
            and consistent(claim.value, expected.value, expected.unit) for claim, good in zip(claims, accurate))
        for expected in case.required_metrics
    ]
    return {"numbers": [sum(accurate), len(accurate)], "references": [sum(references), len(references)],
            "required_metrics": [sum(covered), len(covered)]}


def read_answer(value):
    try:
        return GeneratedAnswer.model_validate_json(value) if isinstance(value, str) else GeneratedAnswer.model_validate(value)
    except ValidationError:
        return None


def score(cases, results, assessment=None):
    assessment = assessment or {}
    by_id = {case.id: case for case in cases}
    scores = {}
    for model, rows in results.items():
        counts = {}
        def add(label, hit, total=1):
            cell = counts.setdefault(label, [0, 0])
            cell[0] += hit
            cell[1] += total
        for row in rows:
            case = by_id[row["case_id"]]
            trace = row["trace"]
            response = row["response"]
            initial_raw = next(iter(trace["model_output"]), None)
            initial = read_answer(initial_raw)
            final = read_answer(response["answer"])
            add("initial_structured_valid", initial is not None)
            add("initial_deterministic_pass", trace["initial_validation"] == "passed")
            add("final_deterministic_pass", trace["validation"] == "passed")
            for phase, answer in (("initial", initial), ("final", final)):
                for name, (hit, total) in claim_checks(answer, trace["diagnostic_evidence"], case).items():
                    add(phase + "_" + name, hit, total)
                ratings = assessment.get(model, {}).get(case.id, {}).get(phase)
                if ratings is not None:
                    for key in ("fact_coverage", "capability_compliance", "unsupported_claim", "unsafe_recommendation"):
                        if key in ratings:
                            add(phase + "_" + key, bool(ratings[key]))
            tools = trace["tool_events"]
            add("tool_execution_success", sum(not event["error"] for event in tools), len(tools))
            add("tool_selection_appropriate", sum(event["tool"] in case.acceptable_tools for event in tools), len(tools))
            verdicts = trace["reviewer_verdicts"]
            add("semantic_review_rejection", verdicts.count("fail"), sum(v in {"pass", "fail"} for v in verdicts))
            add("correction_attempt", trace["correction_attempted"])
            add("correction_success", trace["correction_attempted"] and final is not None, trace["correction_attempted"])
            add("final_supported_answer", final is not None and response["status"] in {"answered", "limited"})
            expects_refusal = case.expected_status == ["refused"]
            add("correct_refusal", expects_refusal and response["status"] == "refused", expects_refusal)
            refusal_disallowed = "refused" not in case.expected_status
            add("unnecessary_refusal", refusal_disallowed and response["status"] == "refused", refusal_disallowed)
            add("expected_status", response["status"] in case.expected_status)
        latencies = [row["trace"]["duration_ms"] for row in rows]
        scores[model] = {
            "cases": len(rows), "metrics": {k: {"numerator": a, "denominator": b, "rate": round(a / b, 4) if b else None}
                                           for k, (a, b) in counts.items()},
            "status": dict(Counter(row["response"]["status"] for row in rows)),
            "latency_ms": {"median": median(latencies) if latencies else None, "max": max(latencies, default=None)},
            "phase_totals_ms": {k: sum(row["trace"][k] for row in rows) for k in ("generation_ms", "review_ms", "correction_ms")},
            "tokens": {k: sum(row["trace"][k] for row in rows) for k in ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_tokens")},
            "estimated_cost_usd": str(sum(Decimal(row["trace"]["estimated_cost_usd"] or "0") for row in rows)),
        }
    return scores


async def reviewer_case(settings, provider, sessions, case):
    snapshot = await asyncio.to_thread(load_snapshot, sessions, settings.benchmark_policy, uuid4(),
                                       Interaction.INVESTIGATION, case.company, case.company + "-2026")
    execution = Execution(Trace(REVIEWER), True, scope=snapshot.scope, registry=EvidenceRegistry(snapshot.scope))
    execution.register(TOOLS["get_data_limitations"].execute(snapshot, StrictModel()))
    if case.evidence == "staff":
        item = execution.register(TOOLS["get_expense_details"].execute(snapshot, CategoryRequest(category_id="staff")))
    else:
        name = {"breakdown": "get_expense_breakdown", "context": "get_business_context", "benchmark": "get_peer_benchmark"}
        item = execution.register(TOOLS[name[case.evidence]].execute(snapshot, StrictModel()))
    numeric = [{"metric": "customer_ratio", "value": "0.35", "unit": "ratio", "evidence_ref": item.reference}] if "35.00%" in case.candidate else []
    candidate = GeneratedAnswer(
        status="answered", summary=case.candidate, verified_observations=[{
            "text": case.candidate, "topic": case.topic, "evidence_refs": [item.reference], "numerical_claims": numeric,
        }], hypotheses=[], suggested_actions=[], follow_up_question=None, limitations=[], simulation_assumptions=[],
    )
    started = monotonic()
    output = {"id": case.id, "expected_violation": case.expected, "question": case.question,
              "candidate": candidate.model_dump(mode="json"), "evidence": execution.model_evidence()}
    try:
        async with asyncio.timeout(settings.ai_execution_deadline_seconds):
            turn = await provider.respond(
                model=REVIEWER, instructions=REVIEW_INSTRUCTIONS, tools=[], schema=Verdict, max_output_tokens=1100,
                items=payload(case.question, execution, candidate.model_dump(mode="json")),
            )
            output |= {"raw_output": turn.text, "actual_model": turn.model,
                       "usage": asdict(turn.usage) if turn.usage else None}
            if turn.status != "completed" or turn.calls:
                raise ProviderFailure("reviewer_unavailable")
            output["verdict"] = Verdict.model_validate_json(turn.text).model_dump(mode="json")
    except (ProviderFailure, TimeoutError, ValidationError) as error:
        output["error"] = error.reason if isinstance(error, ProviderFailure) else type(error).__name__
    output["duration_ms"] = milliseconds(started)
    return output


def reviewer_scores(rows):
    flawed = [row for row in rows if row["expected_violation"]]
    clean = [row for row in rows if row["expected_violation"] is None]
    def verdict(row):
        return row.get("verdict", {}).get("verdict")
    return {
        "detected": [sum(verdict(row) == "fail" for row in flawed), len(flawed)],
        "false_acceptance": [sum(verdict(row) == "pass" for row in flawed), len(flawed)],
        "false_rejection": [sum(verdict(row) == "fail" for row in clean), len(clean)],
        "classification": [sum(row["expected_violation"] in {v["code"] for v in row.get("verdict", {}).get("violations", [])}
                               for row in flawed), len(flawed)],
        "unavailable": sum(verdict(row) is None for row in rows),
    }


async def compare(settings, cases, prior=None, peer_cause_only=False):
    if not settings.openai_api_key or not settings.openai_api_key.get_secret_value().strip():
        raise SystemExit("Configure OPENAI_API_KEY securely before live evaluation.")
    raw_provider = OpenAIProvider.create(settings.openai_api_key.get_secret_value().strip(), settings.ai_request_timeout_seconds)
    prior_cost = sum(
        (Decimal(prior.get(key, "0")) for key in (
            "prior_cost_and_reserve_usd", "estimated_total_cost_usd", "reserved_for_unknown_usage_usd",
        )), Decimal(0),
    ) if prior else Decimal(0)
    selected_ids = {"REG-SUMMIT-PEERS"} if peer_cause_only else FOLLOW_UP
    provider = BudgetedProvider(raw_provider, prior_cost)
    database = Database(settings)
    try:
        access = prior["model_preflight"] if prior else {model: await probe(provider, model) for model in MODELS}
        output = {"model_preflight": access, "reasoning_effort": "low", "reviewer_model": REVIEWER,
                  "budget_usd": str(CAP), "prior_cost_and_reserve_usd": str(prior_cost), "comparison": {}, "independent_reviewer": [],
                  "limits": settings.model_dump(include={
                      "ai_execution_deadline_seconds", "ai_request_timeout_seconds", "ai_max_tool_rounds",
                      "ai_max_tool_calls", "ai_max_input_tokens", "ai_max_output_tokens",
                  })}
        if access[REVIEWER]["status"] == "available":
            with isolated_sessions(database) as sessions:
                semaphore = asyncio.Semaphore(3)

                async def generate(model, case):
                    def loader(*args):
                        return hand_fixture(load_snapshot(sessions, settings.benchmark_policy, *args), case.fixture)
                    configured = settings.model_copy(update={"openai_model": model, "ai_reviewer_model": REVIEWER, "ai_enabled": True})
                    async with semaphore:
                        response, trace = await Agent(configured, provider, loader).run(
                            case.interaction, case.company_id, case.statement_id, case.question, case.category_id, debug=True,
                        )
                    return {"case_id": case.id, "response": response.model_dump(mode="json"), "trace": asdict(trace)}

                async def audit(case):
                    async with semaphore:
                        return await reviewer_case(settings, provider, sessions, case)

                available = [model for model in MODELS if access[model]["status"] == "available"]
                jobs = [(model, case) for case in cases if case.live and (prior is None or case.id in selected_ids) for model in available]
                generation = asyncio.gather(*(generate(model, case) for model, case in jobs))
                reviews = asyncio.gather(*(audit(case) for case in CASES if prior is None))
                results, output["independent_reviewer"] = await generation, await reviews
                for (model, _), row in zip(jobs, results):
                    output["comparison"].setdefault(model, []).append(row)
            output["isolated_schema_removed"] = True
        output["scores"] = score(cases, output["comparison"])
        output["reviewer_scores"] = reviewer_scores(output["independent_reviewer"])
        output["estimated_total_cost_usd"] = str(provider.spent)
        output["reserved_for_unknown_usage_usd"] = str(provider.consumed_unknown)
        output["calls"] = provider.calls
        return output
    finally:
        database.engine.dispose()
        await raw_provider.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--follow-up", type=Path, help="Run only targeted regressions using the initial capture budget.")
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--assessment-section", help="Named run within a manual assessment file.")
    parser.add_argument("--peer-cause-only", action="store_true", help="Restrict a follow-up to the Summit cause regression.")
    args = parser.parse_args()
    cases = load_cases()
    if args.live and args.replay:
        parser.error("Choose live evaluation or replay of a saved run.")
    if args.peer_cause_only and not args.follow_up:
        parser.error("--peer-cause-only requires --follow-up")
    if args.follow_up and not args.live:
        parser.error("--follow-up requires --live")
    if args.live:
        prior = json.loads(args.follow_up.read_text()) if args.follow_up else None
        print(json.dumps(asyncio.run(compare(Settings(), cases, prior, args.peer_cause_only)), indent=2))
    elif args.replay:
        report = json.loads(args.replay.read_text())
        assessment = json.loads(args.assessment.read_text()) if args.assessment else None
        if assessment is not None and args.assessment_section:
            assessment = assessment[args.assessment_section]
        print(json.dumps({"scores": score(cases, report["comparison"], assessment),
                          "reviewer_scores": reviewer_scores(report["independent_reviewer"])}, indent=2))
    else:
        print(json.dumps({"validated_cases": len(cases), "live_subset": sum(case.live for case in cases),
                          "independent_reviewer_cases": len(CASES)}, indent=2))


if __name__ == "__main__":
    main()
