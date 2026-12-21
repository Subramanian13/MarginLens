from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from uuid import uuid4

from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.benchmarking.cohort import PnlCoverage
from app.benchmarking.schemas import Limitation
from app.financial.seed import seed_dataset, seed_meridian
from app.financial.synthetic import generate
from app.database import Base
from app.memory.schemas import ConfirmationItem, ConfirmProposals, FactInput, ProposalCandidate
from app.memory.service import confirm, stage_proposals

from ..context import Snapshot


@contextmanager
def isolated_sessions(database, *, with_confirmed_history=True):
    schema = f"marginlens_eval_{uuid4().hex}"
    with database.engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        engine = database.engine.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine)
        with sessions() as db:
            seed_dataset(db, generate())
            seed_meridian(db)
            if with_confirmed_history:
                proposal, = stage_proposals(db, "SME-004", "SME-004-2026", [(
                    "driver_employment_model", ProposalCandidate(intent="change", fact=FactInput(
                        value="partially_outsourced", effective_from="2025-10-01",
                    )),
                )])
                confirm(db, "SME-004", ConfirmProposals(
                    confirm=True, proposals=[ConfirmationItem(proposal_id=proposal.proposal_id)],
                ))
        yield sessions
    finally:
        with database.engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


def hand_fixture(snapshot: Snapshot, fixture: str | None) -> Snapshot:
    if fixture is None:
        return snapshot
    original = snapshot.benchmark
    coverage = original.diagnostics.customer_pnl
    response = original.response
    statement = None
    peer_margin = None
    detailed = snapshot.detailed_pnl
    changes = dict(
        capability="unavailable", availability="unavailable", selected_method=None, benchmark_margin=None,
        supplementary_statistics=None, peer_count=None, selected_turnover_tolerance=None, margin_gap=None,
        reliability="insufficient_peers", limitations=[Limitation.INSUFFICIENT_PEERS], manual_simulation_available=False,
    )
    if fixture == "median":
        # Controlled median equals the observed 10% margin. The benchmark has no additive breakdown.
        changes.update(capability="margin_only", availability="median_only", selected_method="median",
                       benchmark_margin=Decimal(".10"), margin_gap=Decimal(0), reliability="median_fallback",
                       peer_count=25, selected_turnover_tolerance=Decimal(".25"),
                       limitations=[Limitation.PNL_REQUIRES_MEAN, Limitation.HIGH_SENSITIVITY])
        peer_margin = Fraction(1, 10)
    elif fixture in {"negative", "zero"}:
        loss = Decimal(-10_000 if fixture == "negative" else 0)
        changes.update(customer_turnover=Decimal(100_000), customer_ebitda=loss, customer_margin=loss / 100_000)
    elif fixture in {"observed_zero", "missing_expense"}:
        source = original.simulation_statement
        amounts = dict(coverage.reported_amounts)
        if fixture == "observed_zero":
            amounts["insurance"] = Decimal(0)
        else:
            del amounts["insurance"]
        # £2m less £1.8m original expenses once £100k insurance becomes zero yields £200k.
        # A separately reported £320k EBITDA is used only when all hand-set values reconcile.
        amounts["other"] -= Decimal(120_000)
        earnings = Decimal(320_000)
        coverage = PnlCoverage(
            comparable=fixture == "observed_zero", reported_zero=["insurance"] if fixture == "observed_zero" else [],
            missing=["insurance"] if fixture == "missing_expense" else [], non_applicable=coverage.non_applicable,
            unclassified=[], reported_amounts=amounts,
        )
        changes.update(customer_ebitda=earnings, customer_margin=Decimal(".16"))
        if coverage.comparable:
            assert source.turnover - sum(amounts.values()) == earnings
            statement = source.model_copy(update={"reported_ebitda": earnings})
            changes.update(manual_simulation_available=True)
        else:
            changes["limitations"] = [Limitation.PNL_INCOMPARABLE, Limitation.INSUFFICIENT_PEERS]
    else:
        raise ValueError(f"Unknown hand fixture {fixture}")
    response = response.model_copy(update=changes)
    return replace(
        snapshot, detailed_pnl=detailed, scope=snapshot.scope.model_copy(update={
            "capability": response.capability, "benchmark_available": response.benchmark_margin is not None,
        }), benchmark=replace(
            original, response=response, diagnostics=original.diagnostics.model_copy(update={"customer_pnl": coverage}),
            attribution=None, peer_margin=peer_margin, simulation_statement=statement,
        ),
    )
