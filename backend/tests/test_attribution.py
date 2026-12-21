import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.benchmarking.attribution import evaluate_attribution, ranked_expenses
from app.benchmarking.cohort import CohortSelection, Peer, check_expenses
from app.benchmarking.policy import BenchmarkPolicy
from app.benchmarking.schemas import BenchmarkResponse, Limitation
from app.benchmarking.service import BenchmarkDiagnostics, BenchmarkResult, choose_benchmark
from app.benchmarking.simulation import (
    Adjustment, CategoryRequest, ManualRequest, benchmark_simulation, manual_simulation,
)
from app.benchmarking.statistics import calculate_statistics
from app.financial.demos import generate_meridian
from app.financial.manifest import build_manifest
from app.financial.models import Expense
from app.financial.schemas import StatementRecord
from app.financial.synthetic import CURRENT_PERIOD, DEFAULT_SEED, generate
from app.financial.validation import validate, validate_synthetic

POLICY = BenchmarkPolicy(minimum_peers=3)


def fixture_statement(identifier, turnover, staff, fuel, *, ebitda=None):
    turnover, staff, fuel = map(Decimal, (turnover, staff, fuel))
    record = StatementRecord(
        statement_id=identifier, company_id=identifier, period_start=CURRENT_PERIOD[0],
        period_end=CURRENT_PERIOD[1], turnover=turnover,
        reported_ebitda=turnover - staff - fuel if ebitda is None else Decimal(ebitda),
        currency="GBP", accounting_basis="accrual", source="synthetic", has_detailed_pnl=True,
    )
    amounts = {"staff": staff, "fuel": fuel, "maintenance": 0, "insurance": 0, "premises": 0, "other": 0}
    lines = [
        Expense(expense_id=f"{identifier}-{key}", statement_id=identifier, category_id=key,
                amount=Decimal(value), source="synthetic")
        for key, value in amounts.items()
    ]
    pnl, _ = check_expenses(record, "49410", lines)
    return record, pnl


def peer(identifier, turnover, staff, fuel, distance="0", **kwargs):
    record, pnl = fixture_statement(identifier, turnover, staff, fuel, **kwargs)
    # Callers may deliberately present inconsistent fixture data to test reconciliation.
    return Peer(record, Fraction(distance), pnl)


@pytest.fixture
def sample():
    customer, coverage = fixture_statement("customer", "100", "70", "20")
    peers = [peer("a", "100", "40", "35"), peer("b", "200", "100", "50"), peer("c", "300", "150", "90")]
    return customer, coverage, peers


def response_for(customer):
    return BenchmarkResponse(
        statement_id=customer.statement_id, period_start=customer.period_start, period_end=customer.period_end,
        customer_turnover=customer.turnover, customer_ebitda=customer.reported_ebitda,
        customer_margin=customer.ebitda_margin, availability="unavailable", selected_method=None,
        benchmark_margin=None, supplementary_statistics=None, selected_turnover_tolerance=None, peer_count=None,
        reliability="customer_ineligible", limitations=[], preliminary_detailed_pnl_eligible=False,
        policy_version=POLICY.version,
    )


def analyze(customer, coverage, preferred, expanded=None):
    response = response_for(customer)
    expanded = preferred if expanded is None else expanded
    if len(preferred) >= POLICY.minimum_peers:
        selected, tolerance = preferred, POLICY.preferred_turnover_tolerance
    elif len(expanded) >= POLICY.minimum_peers:
        selected, tolerance = expanded, POLICY.expanded_turnover_tolerance
    else:
        selected, tolerance = [], None
    picked, complete, expenses, attribution, margin = choose_benchmark(
        response, customer, coverage, CohortSelection(
            preferred=preferred, expanded=expanded, selected=selected, tolerance=tolerance,
        ), POLICY,
    )
    return BenchmarkResult(
        response, BenchmarkDiagnostics(
            exact_sic_population=len(expanded), period_compatible_population=len(expanded),
            financially_eligible_population=len(expanded), exclusions={}, preferred=picked,
            expanded=picked, selected=picked, customer_pnl=coverage,
            complete_candidate=complete, expense_statistics=expenses,
        ), attribution, margin, customer,
    )


def manual(result, **adjustments):
    return manual_simulation(result, ManualRequest(adjustments=[
        Adjustment(category_id=key, reduction_percentage=percentage) for key, percentage in adjustments.items()
    ]))


def test_reference_checksum_and_meridian_reconciliation():
    reference = generate()
    manifest = build_manifest(reference, DEFAULT_SEED, validate_synthetic(reference))
    reference_path = Path(__file__).resolve().parents[2] / "data" / "synthetic-manifest.json"
    assert len(reference.companies) == 500
    assert manifest["sha256"] == "4a13ab9ed00484d58374ad9a827e941e45cb12b513aa11f31ceb01ec4cc1cd60"
    if reference_path.exists():
        assert manifest == json.loads(reference_path.read_text())
    meridian = generate_meridian()
    assert meridian == generate_meridian()
    assert validate(meridian).errors == []
    assert sum(row.amount for row in meridian.expenses) == Decimal("1900000.00")
    assert meridian.statements[0].ebitda_margin == Decimal(".05")
    assert all(row.confirmation_status == "unconfirmed" for row in meridian.contexts)
    assert all(row.company_id != "SME-004" for row in reference.companies)


def test_expense_arithmetic_and_waterfall(sample):
    customer, coverage, peers = sample
    result = analyze(customer, coverage, peers)
    assert result.response.capability == "full_attribution"
    assert result.response.selected_turnover_tolerance == Decimal(".25")
    assert result.response.benchmark_margin == result.attribution.totals.peer_margin == Decimal(".23333333")
    assert result.response.peer_count == result.diagnostics.selected.complete_pnl_count == 3
    expenses = {row.category_id: row for row in result.attribution.expenses}
    staff, fuel = expenses["staff"], expenses["fuel"]
    assert staff.customer_ratio == Decimal(".7")
    assert staff.peer_mean_ratio == Decimal(".46666667")  # Revenue-weighted would be 290/600.
    assert staff.peer_mean_ratio != Decimal("0.48333333")
    assert staff.contribution == Decimal(".23333333")
    assert staff.relative_difference == Decimal(".5")
    assert staff.monetary_equivalent == Decimal("23.33")
    assert fuel.contribution == Decimal("-.1")
    assert fuel.relative_difference == Decimal("-.33333333")
    assert expenses["maintenance"].customer_status == "observed_zero"
    assert expenses["contractors"].customer_status == "verified_non_applicable"
    assert expenses["contractors"].relative_difference is None

    totals = result.attribution.totals
    assert totals.net_gap == Decimal(".13333333")
    assert totals.positive_contributions == Decimal(".23333333")
    assert totals.negative_contributions == Decimal("-.1")
    assert totals.monetary_equivalent == Decimal("13.33")
    assert totals.reconciliation_residual == 0
    assert totals.waterfall[0].start_margin == Decimal(".1")
    assert sum(step.contribution for step in totals.waterfall) == totals.net_gap
    assert totals.waterfall[-1].end_margin == totals.peer_margin


def test_above_benchmark_and_rankings(sample):
    _, _, peers = sample
    customer, coverage = fixture_statement("customer", "100", "40", "20")
    result = analyze(customer, coverage, peers)
    assert result.attribution.totals.net_gap < 0
    assert result.attribution.totals.waterfall[-1].end_margin == result.response.benchmark_margin
    attr = result.attribution
    assert [line.category_id for line in ranked_expenses(attr, customer.turnover, "absolute", "below")] == ["fuel", "staff"]
    assert [line.category_id for line in ranked_expenses(attr, customer.turnover, "relative", "below")] == ["staff", "fuel"]
    assert not ranked_expenses(attr, customer.turnover, "positive", "above")
    equal = ranked_expenses(attr, customer.turnover, "positive", "equal")
    assert len(equal) == 7 and all(row.contribution == 0 for row in equal)
    assert ranked_expenses(attr, customer.turnover, "amount", "all")[0].category_id == "staff"


def test_complete_band_expands_on_count_and_falls_back_when_insufficient(sample):
    customer, coverage, peers = sample
    margin_only = peers[0].statement.model_copy(update={
        "statement_id": "margin-only", "company_id": "margin-only", "has_detailed_pnl": False,
    })
    incomplete = Peer(margin_only, Fraction(0), peers[0].pnl.model_copy(update={"comparable": False}))
    preferred = [incomplete, *peers[:2]]
    expanded = [*preferred, peers[2]]
    complete = analyze(customer, coverage, preferred, expanded)
    assert complete.response.peer_count == 3
    assert complete.response.selected_turnover_tolerance == Decimal(".50")
    assert complete.response.benchmark_margin == Decimal(".23333333")
    fallback = analyze(customer, coverage, preferred)
    assert fallback.response.capability == "margin_only"
    assert fallback.response.benchmark_margin == Decimal(".25")
    assert Limitation.PNL_INSUFFICIENT in fallback.response.limitations


def test_expense_unreliability_uses_margin_policy_without_expanding_for_reliability():
    customer, coverage = fixture_statement("customer", "100", "60", "30")
    preferred = [peer(str(index), "100", "50", "40") for index in range(4)]
    preferred.append(peer("extreme", "100", "0", "90"))
    expanded = preferred + [peer("beyond", "140", "70", "56", ".4")]
    result = analyze(customer, coverage, preferred, expanded)
    assert result.response.benchmark_margin == Decimal(".1")
    assert result.response.capability == "margin_only"
    assert result.response.selected_turnover_tolerance == Decimal(".25")
    assert result.attribution is None
    assert result.diagnostics.expense_statistics["fuel"].sensitivity == "high"
    assert result.diagnostics.expense_statistics["fuel"].mean_sensitivity_pp == Decimal("10")
    assert result.diagnostics.expense_statistics["fuel"].remaining_count == 4
    assert Limitation.PNL_UNRELIABLE in result.response.limitations


def test_median_fallback_cannot_support_additive_attribution():
    customer, coverage = fixture_statement("customer", "100", "60", "30")
    peers = [peer(str(index), "100", "50", "40") for index in range(4)]
    peers.append(peer("loss", "100", "50", "100"))
    result = analyze(customer, coverage, peers)
    assert result.response.capability == "margin_only"
    assert result.response.selected_method == "median"
    assert result.attribution is None
    assert Limitation.PNL_REQUIRES_MEAN in result.response.limitations


def test_material_reconciliation_failure_is_not_patched(sample):
    customer, coverage, peers = sample
    invalid = peers[0].statement.model_copy(update={"reported_ebitda": Decimal("26")})
    peers[0] = Peer(invalid, peers[0].distance, peers[0].pnl)
    stats = calculate_statistics([row.statement for row in peers], POLICY)
    attempt = evaluate_attribution(customer, coverage, peers, stats, POLICY)
    assert attempt.attribution is None
    assert attempt.limitation == Limitation.PNL_RECONCILIATION_FAILED


def test_missing_applicable_expense_cannot_be_filled(sample):
    customer, coverage, peers = sample
    amounts = coverage.reported_amounts.copy()
    del amounts["maintenance"]
    missing = coverage.model_copy(update={"reported_amounts": amounts, "missing": ["maintenance"], "comparable": False})
    assert missing.exhaustive_amounts() is None
    result = analyze(customer, missing, peers)
    assert result.attribution is None
    assert manual(result, maintenance=".1").limitations == ["EXPENSE_AMOUNT_NOT_OBSERVED"]


@pytest.mark.parametrize(("adjustments", "reduction", "ebitda"), [
    ({"fuel": ".1"}, "2.00", "12.00"),
    ({"staff": ".05", "fuel": ".1"}, "5.50", "15.50"),
    ({"fuel": "0"}, "0.00", "10.00"),
    ({"fuel": "1"}, "20.00", "30.00"),
    ({"maintenance": "1"}, "0.00", "10.00"),
])
def test_manual_simulation_without_benchmark(sample, adjustments, reduction, ebitda):
    customer, coverage, _ = sample
    result = analyze(customer, coverage, [])
    simulation = manual(result, **adjustments)
    assert simulation.availability == "available"
    assert simulation.result.total_expense_reduction == Decimal(reduction)
    assert simulation.result.hypothetical_ebitda == Decimal(ebitda)
    assert simulation.result.remaining_signed_gap is None
    assert all(line.hypothetical_expense >= 0 for line in simulation.result.expenses)
    assert simulation.assumptions.hypothetical and not simulation.assumptions.forecast
    assert customer.reported_ebitda == Decimal("10")


@pytest.mark.parametrize("percentage", ["-0.01", "1.01", "NaN", "Infinity"])
def test_invalid_reduction_percentages(percentage):
    with pytest.raises(ValidationError):
        Adjustment(category_id="fuel", reduction_percentage=percentage)


def test_invalid_and_duplicate_categories():
    with pytest.raises(ValidationError):
        Adjustment(category_id="unknown", reduction_percentage=".1")
    adjustment = Adjustment(category_id="fuel", reduction_percentage=".1")
    with pytest.raises(ValidationError, match="Duplicate"):
        ManualRequest(adjustments=[adjustment, adjustment])


def test_penny_rounding_half_even_and_benchmark_reference(sample):
    customer, coverage = fixture_statement("customer", "100", "70", "0.05")
    simulation = manual(analyze(customer, coverage, []), fuel=".1")
    assert simulation.result.total_expense_reduction == Decimal("0.00")  # Half a penny.
    customer, coverage, peers = sample
    result = analyze(customer, coverage, peers)
    staff = benchmark_simulation(result, CategoryRequest(category_id="staff"))
    assert staff.scenario == "benchmark_reference"
    assert staff.result.expenses[0].hypothetical_expense == Decimal("46.67")
    assert staff.result.expenses[0].reduction_percentage == Decimal(".33333333")
    assert staff.result.remaining_signed_gap == Decimal("-.09996667")
    fuel = benchmark_simulation(result, CategoryRequest(category_id="fuel"))
    assert fuel.availability == "unavailable"
    assert fuel.limitations == ["EXPENSE_RATIO_NOT_ABOVE_PEER"]
    unavailable = benchmark_simulation(analyze(customer, coverage, []), CategoryRequest(category_id="fuel"))
    assert unavailable.limitations == ["BENCHMARK_REFERENCE_REQUIRES_FULL_ATTRIBUTION"]
