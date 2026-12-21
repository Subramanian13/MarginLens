from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from app.benchmarking.api import PUBLIC_MINIMUM_PEERS
from app.benchmarking.policy import BenchmarkPolicy
from app.benchmarking.service import BenchmarkResult, get_benchmark
from app.financial.demos import DEMO_ACCESS
from app.financial.repository import get_context
from app.financial.service import find_demo_statement
from app.memory.service import CUSTOMER_SOURCE, visible_facts
from app.memory.taxonomy import applicable_fields, canonical_value

from .schemas import EvidenceData, ExecutionScope, Interaction

@dataclass(frozen=True)
class Snapshot:
    scope: ExecutionScope
    benchmark: BenchmarkResult
    detailed_pnl: bool
    business_context: EvidenceData


def load_snapshot(
    sessions: sessionmaker[Session], policy: BenchmarkPolicy, request_id: UUID, interaction: Interaction,
    company_id: str, statement_id: str,
) -> Snapshot | None:
    source = DEMO_ACCESS.get(company_id)
    if source is None:
        return None
    public_policy = policy.model_copy(update={"minimum_peers": max(PUBLIC_MINIMUM_PEERS, policy.minimum_peers)})
    with sessions() as session:
        found = find_demo_statement(session, company_id, statement_id)
        if found is None:
            return None
        company, statement = found
        benchmark = get_benchmark(session, company_id, statement_id, public_policy)
        if benchmark is None:
            return None
        scope = ExecutionScope(
            request_id=request_id, company_id=company_id, statement_id=statement_id,
            period_start=statement.period_start, period_end=statement.period_end, interaction=interaction,
            capability=benchmark.response.capability,
            benchmark_available=benchmark.response.benchmark_margin is not None,
        )
        rows = get_context(session, company_id, scope.period_start, scope.period_end)
        facts = visible_facts(rows, company)
        fields = {}
        for fact in facts:
            value = fact.value
            if fact.revision_kind == "confirmation":
                # The confirmation preserves the original stored value, including legacy choice labels.
                if isinstance(value, str):
                    value = value.replace(" ", "_")
                value = canonical_value(company.sic_code, fact.field, value, fact.unit)["value"]
            fields.setdefault(fact.field, []).append({
                "value": value, "unit": fact.unit, "source": fact.source,
                "confirmation_status": fact.confirmation_status,
                "status": "unknown" if fact.value == "unknown" else fact.confirmation_status,
                "effective_from": fact.effective_from.isoformat() if fact.effective_from else None,
                "effective_until": fact.effective_until.isoformat() if fact.effective_until else None,
                "revision_kind": fact.revision_kind,
            })
        evidence = EvidenceData(
            kind="context",
            source="customer_business_context" if any(fact.source == CUSTOMER_SOURCE for fact in facts) else "synthetic_seeded_context",
            available=bool(fields), metrics={},
            details={
                "fields": {
                    key: versions[0] if len(versions) == 1 else {"versions": list(reversed(versions))}
                    for key, versions in fields.items()
                },
                "unavailable_fields": sorted(set(applicable_fields(company.sic_code)) - fields.keys()),
                "independently_verified": False,
            },
        )
        return Snapshot(scope, benchmark, statement.has_detailed_pnl, evidence)
