"""Request-owned financial evidence, with separate provenance for business facts."""
from datetime import date
from enum import StrEnum
import re
from typing import Literal

from pydantic import JsonValue, model_validator

from app.benchmarking.simulation import Scenario, SimulationAssumptions
from app.financial.taxonomy import CATEGORIES
from app.memory.taxonomy import FIELDS, canonical_value

from .schemas import EvidenceData, ExecutionScope, Metric, PublicEvidence, StrictModel


class EvidenceType(StrEnum):
    CUSTOMER = "customer_financial_fact"
    BENCHMARK = "aggregate_peer_benchmark_fact"
    ATTRIBUTION = "accounting_attribution_fact"
    SIMULATION = "hypothetical_simulation_result"
    REPORTED = "customer_reported_business_context"
    SEEDED = "synthetic_seeded_business_context"
    LIMITATION = "data_limitation"
    METHODOLOGY = "methodology_fact"


TYPES = {
    "summary": EvidenceType.CUSTOMER, "benchmark": EvidenceType.BENCHMARK,
    "expense_breakdown": EvidenceType.ATTRIBUTION, "expense_details": EvidenceType.ATTRIBUTION,
    "simulation": EvidenceType.SIMULATION, "limitations": EvidenceType.LIMITATION,
    "methodology": EvidenceType.METHODOLOGY,
}


class RegisteredMetric(Metric):
    evidence_type: EvidenceType
    category_id: str | None


class ContextVersion(StrictModel):
    field: str
    value: JsonValue
    unit: str | None
    source: Literal["synthetic_demo", "synthetic_demo_supplement", "customer_reported"]
    confirmation_status: Literal["unconfirmed", "confirmed"]
    effective_from: date
    effective_until: date | None
    revision_kind: Literal["recorded", "change", "correction", "confirmation"]
    evidence_type: EvidenceType

    @model_validator(mode="after")
    def check_provenance(self):
        is_reported = self.source == "customer_reported"
        if is_reported != (self.confirmation_status == "confirmed") or self.evidence_type != (
            EvidenceType.REPORTED if is_reported else EvidenceType.SEEDED
        ):
            raise ValueError("invalid context provenance")
        rule = FIELDS.get(self.field)
        if rule is None:
            raise ValueError("unknown context field")
        sic = {"transport": "49410", "construction": "41202", "common": ""}[rule.group]
        value = self.value
        if not is_reported and self.field == "driver_employment_model" and value == "directly employed":
            value = "directly_employed"
        canonical_value(sic, self.field, value, self.unit)
        if self.effective_until is not None and self.effective_until < self.effective_from:
            raise ValueError("invalid context interval")
        return self


class EvidenceEntry(StrictModel):
    scope: ExecutionScope
    item: PublicEvidence
    types: tuple[EvidenceType, ...]
    metrics: dict[str, RegisteredMetric]
    benchmark_method: Literal["arithmetic_mean", "median"] | None = None
    eligible_peer_count: int | None = None
    cohort_reference: str | None = None
    reliability: str | None = None
    simulation_assumptions: tuple[str, ...] = ()
    simulation_scenario: Scenario | None = None
    simulation_policy: SimulationAssumptions | None = None
    context_versions: tuple[ContextVersion, ...] = ()

    def for_model(self) -> dict:
        """Omit owner identifiers from provider requests. The registry retains them."""
        return self.item.model_dump(mode="json") | {
            "evidence_types": self.types,
            "benchmark_method": self.benchmark_method,
            "cohort_reference": self.cohort_reference,
        }


class EvidenceRegistry:
    def __init__(self, scope: ExecutionScope) -> None:
        self.scope = scope
        self.entries: dict[str, EvidenceEntry] = {}

    def register(self, data: EvidenceData) -> PublicEvidence:
        ref = f"E{len(self.entries) + 1}"
        versions = []
        if data.kind == "context":
            for field, values in data.details.get("fields", {}).items():
                for value in values.get("versions", [values]):
                    if not value.get("effective_from"):
                        raise ValueError("context has no effective period")
                    versions.append(ContextVersion.model_validate(
                        {k: v for k, v in value.items() if k != "status"} | {
                            "field": field, "evidence_type": EvidenceType.REPORTED
                            if value["source"] == "customer_reported" else EvidenceType.SEEDED,
                        }
                    ))
            types = tuple(sorted({v.evidence_type for v in versions})) or (EvidenceType.LIMITATION,)
        else:
            types = (TYPES[data.kind] if data.available else EvidenceType.LIMITATION,)
        measures = {}
        for name, fact in data.metrics.items():
            category = name.split(".", 1)[0] if "." in name else data.details.get("category_id")
            if category is not None and category not in CATEGORIES:
                raise ValueError("unknown evidence category")
            source_type = types[0]
            if data.kind == "expense_details" and name.startswith("customer_"):
                source_type = EvidenceType.CUSTOMER
            if data.kind in {"expense_details", "expense_breakdown"} and name.split(".")[-1].startswith("peer_"):
                source_type = EvidenceType.BENCHMARK
            if data.kind == "simulation" and (name.startswith("original_") or name.endswith(".original_expense")):
                source_type = EvidenceType.CUSTOMER
            measures[name] = RegisteredMetric(**fact.model_dump(), evidence_type=source_type, category_id=category)
        method = data.details.get("method")
        count = data.metrics.get("peer_count")
        simulation = data.kind == "simulation" and data.available
        item = PublicEvidence(reference=ref, **data.model_dump())
        entry = EvidenceEntry(
            scope=self.scope, item=item, types=types, metrics=measures,
            benchmark_method=method,
            eligible_peer_count=int(count.value) if count is not None else None,
            cohort_reference="selected_statement_cohort" if data.available and method else None,
            reliability=data.details.get("expense_mean_sensitivity") or data.details.get("reliability"),
            simulation_assumptions=tuple(data.details.get("assumptions", [])),
            simulation_scenario=data.details["scenario"] if simulation else None,
            simulation_policy=SimulationAssumptions.model_validate(data.details["backend_assumptions"]) if simulation else None,
            context_versions=tuple(versions),
        )
        if data.kind == "context" and data.available != bool(versions):
            raise ValueError("context availability mismatch")
        for version in versions:
            if version.effective_from > self.scope.period_end or (
                version.effective_until is not None and version.effective_until < self.scope.period_start
            ):
                raise ValueError("context outside accounting period")
        self.entries[ref] = entry
        return item


# Canonical decimal strings avoid exponents and ambiguous locale conversions.
DECIMAL_TEXT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)\Z")
