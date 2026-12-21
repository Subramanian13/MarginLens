from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints, field_validator, model_validator

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
Code = Annotated[str, StringConstraints(min_length=1, max_length=40, pattern=r"^[a-z][a-z0-9_]*$")]
Value = StrictInt | Code | Annotated[list[Code], Field(min_length=1, max_length=12)]
Intent = Literal["fact", "change", "correction"]


class MemoryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExtractionRequest(MemoryModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)] = Field(repr=False)
    statement_id: Identifier | None = None


class ExtractedFact(MemoryModel):
    field: Code
    value: Value | None
    unit: Code | None
    intent: Intent
    effective_from: Annotated[str, Field(max_length=10)] | None
    effective_until: Annotated[str, Field(max_length=10)] | None
    clarification_required: bool
    source_excerpt: Annotated[str, StringConstraints(min_length=1, max_length=240)] = Field(repr=False)


class ExtractionOutput(MemoryModel):
    facts: Annotated[list[ExtractedFact], Field(max_length=8)]


class FactInput(MemoryModel):
    value: Value
    unit: Code | None = None
    effective_from: date | None = None
    effective_until: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.effective_until is not None and (
            self.effective_from is None or self.effective_until < self.effective_from
        ):
            raise ValueError("An end date requires a start date and cannot precede it")
        if self.effective_from is not None and self.effective_from < date(1900, 1, 1):
            raise ValueError("Effective dates must be from 1900 onwards")
        return self


class ProposalCandidate(MemoryModel):
    fact: FactInput
    intent: Intent
    clarification_required: bool = False
    requires_effective_dates: bool = False


class ConfirmationItem(MemoryModel):
    proposal_id: Identifier
    edit: FactInput | None = None
    correction_target_id: Identifier | None = None


class Authorise(MemoryModel):
    confirm: Literal[True]

    @field_validator("confirm", mode="before")
    @classmethod
    def explicitly_true(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required")
        return value


class ConfirmProposals(Authorise):
    proposals: Annotated[list[ConfirmationItem], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def unique_proposals(self) -> Self:
        if len({row.proposal_id for row in self.proposals}) != len(self.proposals):
            raise ValueError("Duplicate proposal ids")
        return self


class DetailProposalRequest(MemoryModel):
    statement_id: Identifier | None = None


class DetailConfirmationRequest(Authorise):
    statement_id: Identifier
    expected_revision: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class CorrectionRequest(Authorise):
    value: Value
    unit: Code | None = None


class ContextFact(MemoryModel):
    context_id: str
    field: str
    value: StrictInt | str | list[str]
    value_type: str
    unit: str | None
    source: str
    confirmation_status: str
    effective_from: date | None
    effective_until: date | None
    recorded_at: datetime
    updated_at: datetime
    state: Literal["active", "corrected", "withdrawn"]
    revision_kind: Literal["recorded", "change", "correction", "confirmation"]
    supersedes_id: str | None
    revision_token: str


class EditorField(MemoryModel):
    kind: Literal["integer", "choice", "choices"]
    choices: tuple[str, ...]
    unit: str | None
    maximum: int | None


class ContextView(MemoryModel):
    company_id: str
    statement_id: str | None
    period_start: date
    period_end: date
    facts: list[ContextFact]
    undated: list[ContextFact]
    unavailable_fields: list[str]


class ProposalView(MemoryModel):
    proposal_id: str
    company_id: str
    statement_id: str | None
    field: str
    proposed: ProposalCandidate
    source_message_ref: str
    existing: ContextFact | None
    status: Literal["pending", "expired", "confirmed", "rejected"]
    expires_at: datetime
    confirmed_context_id: str | None


class ExtractionResponse(MemoryModel):
    status: Literal["proposed", "no_update", "clarification_required", "unavailable"]
    proposals: list[ProposalView]
    limitations: list[str]


class ConfirmationResult(MemoryModel):
    proposal_id: str
    fact: ContextFact
    replayed: bool
