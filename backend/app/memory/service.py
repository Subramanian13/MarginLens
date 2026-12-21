from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
import json
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.financial.demos import DEMO_ACCESS
from app.financial.models import BusinessContext, BusinessContextProposal, Company
from app.financial.repository import get_context
from app.financial.service import find_demo_statement, get_allowed_company

from .schemas import (
    ConfirmProposals, ConfirmationResult, ContextFact, ContextView, CorrectionRequest, DetailConfirmationRequest,
    FactInput, ProposalCandidate, ProposalView,
)
from .taxonomy import applicable_fields, canonical_value

PROPOSAL_LIFETIME = timedelta(days=7)
CUSTOMER_SOURCE = "customer_reported"


class MemoryError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def owner(session: Session, company_id: str, *, lock: bool = False) -> Company:
    if company_id not in DEMO_ACCESS:
        raise MemoryError("company_not_found", 404)
    if lock:
        session.execute(select(Company.company_id).where(Company.company_id == company_id).with_for_update())
    company = get_allowed_company(session, company_id)
    if company is None:
        raise MemoryError("company_not_found", 404)
    return company


def statement_owner(session: Session, company_id: str, statement_id: str | None, *, lock: bool = False) -> Company:
    company = owner(session, company_id, lock=lock)
    if statement_id is not None and find_demo_statement(session, company_id, statement_id) is None:
        raise MemoryError("statement_not_found", 404)
    return company


def fact_view(row: BusinessContext, sic: str) -> ContextFact:
    data = row.context_value
    rule = applicable_fields(sic).get(row.context_key)
    return ContextFact(
        context_id=row.context_id, field=row.context_key, value=data["value"],
        value_type=data.get("type", rule.kind if rule else "legacy"),
        unit=data.get("unit", rule.unit if rule else None),
        source=row.source, confirmation_status=row.confirmation_status, effective_from=row.effective_from,
        effective_until=row.applicable_until, recorded_at=row.created_at, updated_at=row.updated_at,
        state=row.state, revision_kind=row.revision_kind, supersedes_id=row.supersedes_id,
        revision_token=fact_revision(row),
    )


def visible_facts(
    rows: list[BusinessContext], company: Company, fields: set[str] | None = None,
) -> list[ContextFact]:
    allowed = set(applicable_fields(company.sic_code))
    if fields is not None:
        allowed &= fields
    facts = []
    for row in rows:
        if row.context_key not in allowed:
            continue
        reported = row.source == CUSTOMER_SOURCE and row.confirmation_status == "confirmed"
        seeded = row.source == company.source and row.confirmation_status == "unconfirmed"
        if not (reported or seeded):
            continue
        value = row.context_value.get("value")
        unit = row.context_value.get("unit")
        if seeded or row.revision_kind == "confirmation":
            unit = applicable_fields(company.sic_code)[row.context_key].unit if value != "unknown" else None
            if isinstance(value, str):
                value = value.replace(" ", "_")
        try:
            canonical_value(company.sic_code, row.context_key, value, unit)
        except ValueError:
            continue
        facts.append(fact_view(row, company.sic_code))
    return facts


def current_context(
    session: Session, company_id: str, statement_id: str | None, fields: set[str] | None = None,
) -> ContextView:
    company = owner(session, company_id)
    start = end = date.today()
    undated = []
    if statement_id is None:
        rows = list(session.scalars(select(BusinessContext).where(
            BusinessContext.company_id == company_id, BusinessContext.state == "active",
            BusinessContext.effective_from.is_(None),
        ).order_by(BusinessContext.context_key)))
        undated = visible_facts(rows, company, fields)
    else:
        found = find_demo_statement(session, company_id, statement_id)
        if found is None:
            raise MemoryError("statement_not_found", 404)
        _, statement = found
        start, end = statement.period_start, statement.period_end
    facts = visible_facts(get_context(session, company_id, start, end), company, fields)
    considered = set(applicable_fields(company.sic_code)) if fields is None else fields & set(applicable_fields(company.sic_code))
    return ContextView(
        company_id=company_id, statement_id=statement_id, period_start=start, period_end=end,
        facts=facts, undated=undated, unavailable_fields=sorted(considered - {row.field for row in facts + undated}),
    )


def history(session: Session, company_id: str, field: str | None = None) -> list[ContextFact]:
    company = owner(session, company_id)
    query = select(BusinessContext).where(BusinessContext.company_id == company_id)
    if field is not None:
        query = query.where(BusinessContext.context_key == field)
    rows = list(session.scalars(query.order_by(BusinessContext.created_at.desc(), BusinessContext.context_id)))
    return visible_facts(rows, company)


def active_rows(session: Session, company_id: str, key: str) -> list[BusinessContext]:
    query = select(BusinessContext).where(
        BusinessContext.company_id == company_id, BusinessContext.context_key == key, BusinessContext.state == "active",
    ).order_by(BusinessContext.context_id)
    return list(session.scalars(query))


def owned_fact(session: Session, company_id: str, context_id: str) -> BusinessContext:
    row = session.scalar(select(BusinessContext).where(
        BusinessContext.company_id == company_id, BusinessContext.context_id == context_id,
    ))
    if row is None:
        raise MemoryError("fact_not_found", 404)
    return row


def digest(payload: object) -> str:
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def fact_revision(row: BusinessContext) -> str:
    return digest((row.context_id, row.context_key, row.context_value, row.source, row.confirmation_status,
                   row.effective_from, row.effective_until, row.closed_on, row.state, row.updated_at))


def baseline(rows: list[BusinessContext]) -> str:
    return digest([(row.context_id, row.applicable_until) for row in rows])


def preview(rows: list[BusinessContext], start: date | None) -> BusinessContext | None:
    if start is None:
        undated = next((row for row in rows if row.effective_from is None), None)
        return undated or max(rows, key=lambda row: row.effective_from or date.min, default=None)
    return next((row for row in rows if row.effective_from is not None and row.effective_from <= start
                 and (row.applicable_until is None or row.applicable_until >= start)), None)


def proposal_view(
    session: Session, company: Company, row: BusinessContextProposal, now: datetime,
) -> ProposalView:
    candidate = ProposalCandidate.model_validate(row.candidate)
    if row.target_context_id:
        existing = owned_fact(session, company.company_id, row.target_context_id)
    elif candidate.intent == "correction":
        existing = None
    else:
        existing = preview(active_rows(session, company.company_id, row.context_key), candidate.fact.effective_from)
    return ProposalView(
        proposal_id=row.proposal_id, company_id=company.company_id, statement_id=row.statement_id,
        field=row.context_key, proposed=candidate, source_message_ref=row.source_message_ref,
        existing=fact_view(existing, company.sic_code) if existing else None,
        status="expired" if row.status == "pending" and row.expires_at <= now else row.status,
        expires_at=row.expires_at, confirmed_context_id=row.confirmed_context_id,
    )


def seeded_fact_input(company: Company, prior: BusinessContext) -> FactInput | None:
    if prior.source != company.source or prior.confirmation_status != "unconfirmed":
        return None
    facts = visible_facts([prior], company)
    if not facts:
        return None
    fact = facts[0]
    value = fact.value.replace(" ", "_") if isinstance(fact.value, str) else fact.value
    return FactInput(value=value, unit=None if value == "unknown" else fact.unit, effective_from=fact.effective_from, effective_until=fact.effective_until)


def unchanged_seed(company: Company, rows: list[BusinessContext], fact: FactInput) -> BusinessContext | None:
    # An unqualified match on value or start cannot establish which interval was reviewed.
    return next((row for row in rows if row.effective_from == fact.effective_from
                 and row.applicable_until == fact.effective_until and seeded_fact_input(company, row) == fact), None)


def build_proposal(
    session: Session, company: Company, statement_id: str | None, key: str, candidate: ProposalCandidate,
    rows: list[BusinessContext], target: BusinessContext | None, now: datetime, message_ref: str,
) -> ProposalView:
    row = BusinessContextProposal(
        proposal_id=uuid4().hex, company_id=company.company_id, statement_id=statement_id,
        source_message_ref=message_ref, context_key=key, candidate=candidate.model_dump(mode="json"),
        baseline_hash=baseline(rows), target_context_id=target.context_id if target else None,
        status="pending", expires_at=now + PROPOSAL_LIFETIME,
    )
    session.add(row)
    return proposal_view(session, company, row, now)


def stage_detail_confirmation(
    session: Session, company_id: str, statement_id: str | None, context_id: str, *, now: datetime | None = None,
) -> ProposalView:
    now = now or datetime.now(UTC)
    with session.begin():
        company = statement_owner(session, company_id, statement_id, lock=True)
        target = owned_fact(session, company_id, context_id)
        fact = seeded_fact_input(company, target)
        if target.state != "active" or fact is None or fact.value == "unknown":
            raise MemoryError("fact_not_confirmable")
        rows = active_rows(session, company_id, target.context_key)
        candidate = ProposalCandidate(intent="correction", fact=fact)
        previous = session.scalar(select(BusinessContextProposal).where(
            BusinessContextProposal.company_id == company_id, BusinessContextProposal.statement_id == statement_id,
            BusinessContextProposal.target_context_id == context_id, BusinessContextProposal.status == "pending",
            BusinessContextProposal.baseline_hash == baseline(rows), BusinessContextProposal.expires_at > now,
            BusinessContextProposal.candidate == candidate.model_dump(mode="json"),
        ).order_by(BusinessContextProposal.created_at, BusinessContextProposal.proposal_id).limit(1))
        if previous:
            return proposal_view(session, company, previous, now)
        return build_proposal(session, company, statement_id, target.context_key, candidate, rows, target, now, uuid4().hex)


def stage_proposals(
    session: Session, company_id: str, statement_id: str | None, candidates: list[tuple[str, ProposalCandidate]],
    *, now: datetime | None = None,
) -> list[ProposalView]:
    now = now or datetime.now(UTC)
    message_ref = uuid4().hex
    with session.begin():
        company = statement_owner(session, company_id, statement_id)
        output = []
        for key, candidate in candidates:
            try:
                canonical_value(company.sic_code, key, candidate.fact.value, candidate.fact.unit)
            except ValueError:
                continue
            rows = active_rows(session, company_id, key)
            target = None
            if candidate.intent == "correction":
                if candidate.fact.effective_from is not None:
                    target = preview(rows, candidate.fact.effective_from)
                else:
                    target = next((row for row in rows if row.effective_from is None), None)
                    if target is None and len(rows) == 1:
                        target = rows[0]
                if target is None:
                    candidate = candidate.model_copy(update={"clarification_required": True})
            elif candidate.intent == "fact" and not candidate.clarification_required and not candidate.requires_effective_dates:
                target = unchanged_seed(company, rows, candidate.fact)
                if target:
                    candidate = candidate.model_copy(update={"intent": "correction"})
            output.append(build_proposal(session, company, statement_id, key, candidate, rows, target, now, message_ref))
        return output


def pending(session: Session, company_id: str, *, now: datetime | None = None) -> list[ProposalView]:
    now = now or datetime.now(UTC)
    company = owner(session, company_id)
    rows = session.scalars(select(BusinessContextProposal).where(
        BusinessContextProposal.company_id == company_id, BusinessContextProposal.status == "pending",
        BusinessContextProposal.expires_at > now,
    ).order_by(BusinessContextProposal.created_at, BusinessContextProposal.proposal_id))
    return [proposal_view(session, company, row, now) for row in rows]


def find_proposal(session: Session, company_id: str, proposal_id: str) -> BusinessContextProposal:
    row = session.scalar(select(BusinessContextProposal).where(
        BusinessContextProposal.company_id == company_id, BusinessContextProposal.proposal_id == proposal_id,
    ))
    if row is None:
        raise MemoryError("proposal_not_found", 404)
    return row


def validate_value(company: Company, key: str, fact: FactInput) -> dict:
    try:
        return canonical_value(company.sic_code, key, fact.value, fact.unit)
    except ValueError as error:
        raise MemoryError(str(error), 422) from None


def insert_fact(
    session: Session, company: Company, key: str, fact: FactInput, kind: str, predecessor: BusinessContext | None,
) -> BusinessContext:
    value = validate_value(company, key, fact)
    row = BusinessContext(
        context_id=uuid4().hex, company_id=company.company_id, context_key=key, context_value=value,
        effective_from=fact.effective_from, effective_until=fact.effective_until, source=CUSTOMER_SOURCE,
        confirmation_status="confirmed", state="active", revision_kind=kind,
        supersedes_id=predecessor.context_id if predecessor else None,
    )
    session.add(row)
    session.flush()
    return row


def amend(
    session: Session, company: Company, prior: BusinessContext, fact: FactInput,
) -> BusinessContext:
    if prior.state != "active":
        raise MemoryError("fact_not_active")
    if fact.effective_from is not None and fact.effective_from != prior.effective_from:
        raise MemoryError("correction_preserves_effective_dates", 422)
    if fact.effective_until is not None and fact.effective_until != prior.applicable_until:
        raise MemoryError("correction_preserves_effective_dates", 422)
    prior.state = "corrected"
    session.flush()
    replacement = fact.model_copy(update={
        "effective_from": prior.effective_from, "effective_until": prior.applicable_until,
    })
    return insert_fact(session, company, prior.context_key, replacement, "correction", prior)


def record_change(
    session: Session, company: Company, key: str, fact: FactInput, intent: str, today: date,
) -> BusinessContext:
    start, end = fact.effective_from, fact.effective_until
    if start is not None and start > today:
        raise MemoryError("future_effective_date", 422)
    rows = active_rows(session, company.company_id, key)
    if start is None:
        if intent == "change":
            raise MemoryError("dated_change_needs_start", 422)
        if any(row.effective_from is None for row in rows):
            raise MemoryError("undated_value_requires_correction")
        return insert_fact(session, company, key, fact, "recorded", None)
    overlapping = [
        row for row in rows if row.effective_from is not None
        and row.effective_from <= (end or date.max) and (row.applicable_until or date.max) >= start
    ]
    predecessor = None
    if overlapping:
        if intent != "change" or len(overlapping) != 1 or overlapping[0].effective_from >= start:
            raise MemoryError("conflicting_effective_dates")
        predecessor = overlapping[0]
        predecessor.closed_on = start - timedelta(days=1)
    elif intent == "change":
        predecessor = max(
            (row for row in rows if row.effective_from is not None and row.effective_from < start),
            key=lambda row: row.effective_from, default=None,
        )
    return insert_fact(session, company, key, fact, "change" if intent == "change" else "recorded", predecessor)


def confirm(
    session: Session, company_id: str, request: ConfirmProposals, *, now: datetime | None = None,
) -> list[ConfirmationResult]:
    now = now or datetime.now(UTC)
    results = {}
    with session.begin():
        company = owner(session, company_id, lock=True)
        plans = []
        for decision in request.proposals:
            proposal = find_proposal(session, company_id, decision.proposal_id)
            decision_hash = digest(decision.model_dump(mode="json"))
            if proposal.status == "confirmed":
                if proposal.decision_hash != decision_hash:
                    raise MemoryError("confirmation_already_applied")
                fact = owned_fact(session, company_id, proposal.confirmed_context_id)
                results[proposal.proposal_id] = ConfirmationResult(
                    proposal_id=proposal.proposal_id, fact=fact_view(fact, company.sic_code), replayed=True,
                )
                continue
            if proposal.status != "pending":
                raise MemoryError("proposal_not_pending")
            if now >= proposal.expires_at:
                raise MemoryError("proposal_expired", 410)
            rows = active_rows(session, company_id, proposal.context_key)
            if proposal.baseline_hash != baseline(rows):
                raise MemoryError("stale_proposal")
            candidate = ProposalCandidate.model_validate(proposal.candidate)
            fact = decision.edit or candidate.fact
            if candidate.clarification_required and decision.edit is None:
                raise MemoryError("clarification_required", 422)
            if candidate.requires_effective_dates and fact.effective_from is None:
                raise MemoryError("explicit_effective_date_required", 422)
            if decision.correction_target_id and (
                candidate.intent != "correction" or proposal.target_context_id not in (None, decision.correction_target_id)
            ):
                raise MemoryError("invalid_correction_target", 422)
            intent = candidate.intent
            target_id = decision.correction_target_id
            if intent == "correction" and proposal.target_context_id is None and target_id is None and fact.effective_from is not None:
                target = next((row for row in rows if row.effective_from == fact.effective_from), None)
                if target:
                    target_id = target.context_id
            # Compatibility for pending exact-match fact proposals created before targeted confirmation existed.
            if intent == "fact" and fact == candidate.fact and not candidate.clarification_required and not candidate.requires_effective_dates:
                target = unchanged_seed(company, rows, fact)
                if target:
                    intent, target_id = "correction", target.context_id
            plans.append((proposal, intent, fact, target_id, decision_hash))

        for proposal, intent, fact, explicit_target, decision_hash in sorted(
            plans, key=lambda plan: plan[2].effective_from or date.max,
        ):
            if intent == "correction":
                target_id = proposal.target_context_id or explicit_target
                if target_id is None:
                    raise MemoryError("correction_target_required", 422)
                target = owned_fact(session, company_id, target_id)
                if target.context_key != proposal.context_key:
                    raise MemoryError("invalid_correction_target", 422)
                row = amend(session, company, target, fact)
            else:
                row = record_change(session, company, proposal.context_key, fact, intent, now.date())
            proposal.status = "confirmed"
            proposal.confirmed_context_id = row.context_id
            proposal.decision_hash = decision_hash
            results[proposal.proposal_id] = ConfirmationResult(
                proposal_id=proposal.proposal_id, fact=fact_view(row, company.sic_code), replayed=False,
            )
        return [results[decision.proposal_id] for decision in request.proposals]


def reject(session: Session, company_id: str, proposal_id: str) -> ProposalView:
    with session.begin():
        company = owner(session, company_id, lock=True)
        proposal = find_proposal(session, company_id, proposal_id)
        now = datetime.now(UTC)
        if proposal.status == "confirmed":
            raise MemoryError("confirmation_already_applied")
        if proposal.status == "pending" and now >= proposal.expires_at:
            raise MemoryError("proposal_expired", 410)
        proposal.status = "rejected"
        return proposal_view(session, company, proposal, now)


def correct(session: Session, company_id: str, context_id: str, request: CorrectionRequest) -> ContextFact:
    with session.begin():
        company = owner(session, company_id, lock=True)
        prior = owned_fact(session, company_id, context_id)
        row = amend(session, company, prior, FactInput(value=request.value, unit=request.unit))
        return fact_view(row, company.sic_code)


def confirm_detail(session: Session, company_id: str, context_id: str, request: DetailConfirmationRequest) -> ContextFact:
    with session.begin():
        company = statement_owner(session, company_id, request.statement_id, lock=True)
        prior = owned_fact(session, company_id, context_id)
        if fact_revision(prior) != request.expected_revision:
            raise MemoryError("stale_context_fact")
        if (prior.state != "active" or prior.source != company.source or prior.confirmation_status != "unconfirmed"
                or not visible_facts([prior], company) or prior.context_value.get("value") == "unknown"):
            raise MemoryError("fact_not_confirmable")
        prior.state = "corrected"
        session.flush()
        # Keep the original representation and both recorded and operational dates.
        confirmed = BusinessContext(
            context_id=uuid4().hex, company_id=company_id, context_key=prior.context_key,
            context_value=prior.context_value.copy(), effective_from=prior.effective_from,
            effective_until=prior.effective_until, closed_on=prior.closed_on,
            source=CUSTOMER_SOURCE, confirmation_status="confirmed", state="active",
            revision_kind="confirmation", supersedes_id=prior.context_id,
        )
        session.add(confirmed)
        session.flush()
        return fact_view(confirmed, company.sic_code)


def withdraw(session: Session, company_id: str, context_id: str) -> ContextFact:
    with session.begin():
        company = owner(session, company_id, lock=True)
        row = owned_fact(session, company_id, context_id)
        if row.state == "corrected":
            raise MemoryError("fact_not_active")
        row.state = "withdrawn"
        session.flush()
        return fact_view(row, company.sic_code)
