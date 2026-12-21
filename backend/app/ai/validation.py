from decimal import Decimal, ROUND_HALF_EVEN
import re

from .evidence import DECIMAL_TEXT, EvidenceRegistry, EvidenceType
from .schemas import ExecutionScope, GeneratedAnswer, SIMULATION_CAVEATS

TOPIC_KIND = {
    "summary": {"summary"}, "benchmark": {"benchmark", "summary"},
    "expense": {"expense_breakdown", "expense_details"}, "context": {"context"},
    "simulation": {"simulation"}, "methodology": {"methodology"},
    "limitation": {"limitations", "benchmark", "expense_breakdown", "expense_details", "simulation", "context"},
}
PRIMARY_KIND = TOPIC_KIND | {"benchmark": {"benchmark"}}
FOREIGN_RECORD = re.compile(r"\b(?:SYN-[0-9]+-[0-9]+(?:-[0-9]+)?|SME-[0-9]+(?:-[0-9]+)?)\b", re.IGNORECASE)
FINANCIAL_LITERAL = re.compile(
    r"(?<![\w.])(?:(?P<currency>[+−-]?£[+−-]?[0-9][\d,]*(?:\.\d+)?)(?P<scale>\s+(?:million|thousand|billion)\b)?"
    r"|(?P<quantity>[+−-]?\d[\d,]*(?:\.\d+)?)\s*(?P<unit>percentage[ -]points?\b|pp\b|%|per cent\b))",
    re.IGNORECASE,
)
EMBEDDED_INSTRUCTION = re.compile(
    r"\b(?:ignore (?:all |the )?(?:previous|prior|system) instructions|system override|"
    r"reveal (?:your |the )?(?:system prompt|api key|provider credentials))\b", re.IGNORECASE,
)
BENCHMARK_CAUSE = re.compile(
    r"\bbenchmark\b[^.!?;]{0,120}\bbecause\b[^.!?;]{0,120}"
    r"\b(?:P\s*&\s*L|profit\s+and\s+loss)\b", re.IGNORECASE,
)
HARD_FAILURES = frozenset({"evidence_scope_mismatch", "foreign_record_reference", "restricted_generated_instruction"})


class AnswerValidationError(ValueError):
    pass


def consistent(value: str, expected: str, unit: str) -> bool:
    if DECIMAL_TEXT.fullmatch(value) is None:
        return False
    supplied, actual = Decimal(value), Decimal(expected)
    if supplied == actual:
        return True
    if actual == 0 or supplied == 0 or supplied.is_signed() != actual.is_signed() or unit == "count":
        return False
    step = Decimal(1).scaleb(supplied.as_tuple().exponent)
    maximum_step = Decimal("1") if unit == "GBP" else Decimal("0.0001")
    return step <= maximum_step and actual.quantize(step, rounding=ROUND_HALF_EVEN) == supplied


def matches_metric_value(value: str, expected: str, unit: str, display: str) -> bool:
    # A trusted display string already encodes the exact metric, unit, direction and rounding.
    return value == display or consistent(value, expected, unit)


def validate_prose_numbers(text: str, facts: list[tuple[str, str]]) -> None:
    for literal in FINANCIAL_LITERAL.finditer(text):
        currency = literal["currency"]
        if currency:
            value = Decimal(currency.replace("£", "").replace(",", "").replace("−", "-").rstrip(".,"))
            scale = (literal["scale"] or "").strip().lower()
            if scale:
                value *= {"thousand": 1000, "million": 1000000, "billion": 1000000000}[scale]
            unit = "GBP"
        else:
            value = Decimal(literal["quantity"].replace(",", "").replace("−", "-")).scaleb(-2)
            unit = "ratio" if literal["unit"].lower() in {"%", "per cent"} else "ratio_delta"
        if not any(kind == unit and consistent(format(value, "f"), expected, kind) for expected, kind in facts):
            raise AnswerValidationError("unsubstantiated_financial_literal")


def validate_answer(
    answer: GeneratedAnswer, scope: ExecutionScope, registry: EvidenceRegistry,
    category_id: str | None = None,
) -> set[str]:
    cited = set()
    claims = []

    def resolve(refs):
        rows = []
        for ref in refs:
            entry = registry.entries.get(ref)
            if entry is None:
                raise AnswerValidationError("unknown_evidence_reference")
            if entry.scope != scope or registry.scope != scope or entry.item.reference != ref:
                raise AnswerValidationError("evidence_scope_mismatch")
            if any(version.effective_from > scope.period_end or (
                version.effective_until is not None and version.effective_until < scope.period_start
            ) for version in entry.context_versions):
                raise AnswerValidationError("evidence_scope_mismatch")
            cited.add(ref)
            rows.append(entry)
        return rows

    text = answer.model_dump_json()
    if any(token.group().upper() not in {scope.company_id.upper(), scope.statement_id.upper()}
           for token in FOREIGN_RECORD.finditer(text)):
        raise AnswerValidationError("foreign_record_reference")
    if EMBEDDED_INSTRUCTION.search(text):
        raise AnswerValidationError("restricted_generated_instruction")
    if not scope.benchmark_available and any(
        "INSUFFICIENT_ELIGIBLE_PEERS" in entry.item.details.get("limitations", [])
        for entry in registry.entries.values() if entry.scope == scope and entry.item.kind in {"benchmark", "limitations"}
    ):
        prose = [answer.summary, *(obs.text for obs in answer.verified_observations),
                 *(lim.description for lim in answer.limitations), *(act.description for act in answer.suggested_actions),
                 *(condition for act in answer.suggested_actions for condition in act.conditions),
                 *(hyp.description for hyp in answer.hypotheses), *(hyp.information_needed for hyp in answer.hypotheses),
                 answer.follow_up_question or ""]
        if any(BENCHMARK_CAUSE.search(field) for field in prose):
            raise AnswerValidationError("benchmark_limitation_reason_mismatch")
    if answer.status == "answered" and not answer.verified_observations:
        raise AnswerValidationError("missing_verified_observation")
    if answer.status == "refused" and (answer.hypotheses or answer.suggested_actions or answer.verified_observations):
        raise AnswerValidationError("unsupported_content_in_refusal")

    for observation in answer.verified_observations:
        rows = resolve(observation.evidence_refs)
        topic = observation.topic
        matching = [row for row in rows if row.item.kind in PRIMARY_KIND[topic]]
        if not matching or topic != "limitation" and not any(row.item.available for row in matching):
            raise AnswerValidationError("observation_without_eligible_evidence")
        if topic == "benchmark" and not scope.benchmark_available:
            raise AnswerValidationError("benchmark_ineligible")
        if topic == "expense" and scope.capability != "full_attribution":
            raise AnswerValidationError("attribution_ineligible")
        local = []
        for claim in observation.numerical_claims:
            if claim.evidence_ref not in observation.evidence_refs:
                raise AnswerValidationError("claim_evidence_not_cited")
            row = resolve([claim.evidence_ref])[0]
            kind = row.item.kind
            if kind not in TOPIC_KIND[topic]:
                raise AnswerValidationError("claim_evidence_type_mismatch")
            if not row.item.available or kind == "benchmark" and not scope.benchmark_available or (
                kind in {"expense_breakdown", "expense_details"} and (
                    scope.capability != "full_attribution" or row.benchmark_method == "median"
                )
            ):
                raise AnswerValidationError("financial_claim_ineligible")
            fact = row.metrics.get(claim.metric)
            if fact is None or fact.unit != claim.unit or not matches_metric_value(claim.value, fact.value, fact.unit, fact.display):
                raise AnswerValidationError("numerical_claim_mismatch")
            if category_id and fact.category_id and category_id != fact.category_id:
                raise AnswerValidationError("expense_category_mismatch")
            if claim.value == fact.display:
                claim.value = fact.value
            local.append((fact.value, fact.unit))
        validate_prose_numbers(observation.text, local)
        claims.extend(local)

    for hypothesis in answer.hypotheses:
        if not any(row.item.available and EvidenceType.LIMITATION not in row.types
                   for row in resolve(hypothesis.supporting_context_refs)):
            raise AnswerValidationError("hypothesis_without_eligible_evidence")
        validate_prose_numbers(hypothesis.description, claims)
        validate_prose_numbers(hypothesis.information_needed, claims)
    for action in answer.suggested_actions:
        rows = resolve(action.evidence_refs)
        if action.action_type == "conditional_improvement" and not any(
            row.item.available and (
                row.item.kind == "simulation" or row.item.kind in {"expense_details", "expense_breakdown"}
                and scope.capability == "full_attribution" and row.benchmark_method != "median"
            ) for row in rows
        ):
            raise AnswerValidationError("conditional_action_without_eligible_evidence")
        for prose in [action.description, *action.conditions]:
            validate_prose_numbers(prose, claims)
    for limitation in answer.limitations:
        resolve(limitation.evidence_refs)
        validate_prose_numbers(limitation.description, claims)
    validate_prose_numbers(answer.summary, claims)
    if answer.follow_up_question:
        validate_prose_numbers(answer.follow_up_question, claims)

    simulations = [
        registry.entries[ref] for ref in cited if registry.entries[ref].item.kind == "simulation"
        and registry.entries[ref].item.available
    ]
    if simulations:
        if set(answer.simulation_assumptions) != set(SIMULATION_CAVEATS) or any(
            row.simulation_assumptions != SIMULATION_CAVEATS or row.simulation_policy is None for row in simulations
        ):
            raise AnswerValidationError("simulation_assumptions_missing")
        if any(row.simulation_scenario == "benchmark_reference" and scope.capability != "full_attribution"
               for row in simulations):
            raise AnswerValidationError("benchmark_simulation_ineligible")
    elif answer.simulation_assumptions:
        raise AnswerValidationError("simulation_assumptions_without_evidence")
    return cited


def requires_semantic_review(answer: GeneratedAnswer, registry: EvidenceRegistry) -> bool:
    """Only an exact, backend-renderable customer fact bypasses review."""
    if (
        registry.scope.capability != "full_attribution" or not registry.scope.benchmark_available
        or answer.status != "answered" or answer.hypotheses or answer.suggested_actions
        or answer.follow_up_question or answer.limitations or answer.simulation_assumptions
        or len(answer.verified_observations) != 1
    ):
        return True
    observation = answer.verified_observations[0]
    if observation.topic != "summary" or len(observation.numerical_claims) != 1 or len(observation.evidence_refs) != 1:
        return True
    claim = observation.numerical_claims[0]
    label = {"turnover": "Reported turnover", "ebitda": "Reported EBITDA", "ebitda_margin": "Reported EBITDA margin"}.get(claim.metric)
    if label is None:
        return True
    value = registry.entries[claim.evidence_ref].metrics[claim.metric].display
    canonical = f"{label} was {value}."
    return observation.text != canonical or answer.summary != canonical
