from datetime import date
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints, field_validator

from app.benchmarking.schemas import Capability
from app.benchmarking.simulation import CategoryRequest
from app.financial.taxonomy import CATEGORIES


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Interaction(StrEnum):
    OVERVIEW = "overview"
    EXPENSE = "expense"
    INVESTIGATION = "investigation"


Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Prose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
EvidenceId = Annotated[str, StringConstraints(min_length=1, max_length=64)]
References = Annotated[list[EvidenceId], Field(min_length=1, max_length=8)]
NumberText = Annotated[str, StringConstraints(min_length=1, max_length=50)]
Unit = Literal["GBP", "ratio", "ratio_delta", "count"]
EvidenceKind = Literal["summary", "benchmark", "expense_breakdown", "expense_details", "context", "simulation", "limitations", "methodology"]
Caveat = Literal[
    "turnover_unchanged", "other_expenses_unchanged", "implementation_costs_excluded",
    "indirect_effects_excluded", "hypothetical_not_forecast", "no_guaranteed_savings",
]
SIMULATION_CAVEATS = (
    "turnover_unchanged", "other_expenses_unchanged", "implementation_costs_excluded",
    "indirect_effects_excluded", "hypothetical_not_forecast", "no_guaranteed_savings",
)


class OverviewRequest(StrictModel):
    question: Question | None = None


class ExpenseRequest(CategoryRequest):
    question: Question | None = None


class ConversationTurn(StrictModel):
    question: Question
    summary: Prose


class InvestigationRequest(StrictModel):
    question: Question
    category_id: str | None = None
    history: Annotated[list[ConversationTurn], Field(max_length=3)] = Field(default_factory=list)

    @field_validator("category_id")
    @classmethod
    def known_category(cls, category_id: str | None) -> str | None:
        if category_id is not None and category_id not in CATEGORIES:
            raise ValueError("Unknown expense category")
        return category_id


class AIAvailability(StrictModel):
    status: Literal["available", "disabled", "unavailable"]


class ExecutionScope(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: UUID
    company_id: str
    statement_id: str
    period_start: date
    period_end: date
    interaction: Interaction
    capability: Capability
    benchmark_available: bool


class NumericalClaim(StrictModel):
    evidence_ref: EvidenceId
    metric: str
    value: NumberText
    unit: Unit


class Observation(StrictModel):
    text: Prose
    topic: Literal["summary", "benchmark", "expense", "context", "simulation", "limitation", "methodology"]
    evidence_refs: References
    numerical_claims: Annotated[list[NumericalClaim], Field(max_length=8)]


class Hypothesis(StrictModel):
    description: Prose
    status: Literal["unverified"]
    supporting_context_refs: References
    information_needed: Prose


class SuggestedAction(StrictModel):
    description: Prose
    action_type: Literal["investigation", "conditional_improvement"]
    evidence_refs: References
    conditions: Annotated[list[Prose], Field(min_length=1, max_length=4)]


class CitedLimitation(StrictModel):
    description: Prose
    evidence_refs: References


class GeneratedAnswer(StrictModel):
    status: Literal["answered", "limited", "refused"]
    summary: Prose
    verified_observations: Annotated[list[Observation], Field(max_length=6)]
    hypotheses: Annotated[list[Hypothesis], Field(max_length=3)]
    suggested_actions: Annotated[list[SuggestedAction], Field(max_length=3)]
    follow_up_question: Prose | None
    limitations: Annotated[list[CitedLimitation], Field(max_length=5)]
    simulation_assumptions: Annotated[list[Caveat], Field(max_length=6)]


class Metric(StrictModel):
    value: str
    unit: Unit
    display: str


class EvidenceData(StrictModel):
    kind: EvidenceKind
    source: Literal["deterministic_financial_service", "synthetic_seeded_context", "customer_business_context"]
    available: bool
    metrics: dict[str, Metric]
    details: dict[str, JsonValue]


class PublicEvidence(EvidenceData):
    reference: EvidenceId


class AIResponse(StrictModel):
    request_id: UUID
    interaction: Interaction
    status: Literal["answered", "limited", "refused", "unavailable", "not_found"]
    reason: str | None
    scope: ExecutionScope | None
    answer: GeneratedAnswer | None
    evidence: list[PublicEvidence]
