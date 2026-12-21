from datetime import date
from decimal import Decimal
from fractions import Fraction
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.benchmarking.cohort import check_expenses, select_cohort, turnover_distance
from app.benchmarking.policy import BenchmarkPolicy
from app.benchmarking.schemas import BenchmarkResponse, Limitation
from app.benchmarking.service import CohortDiagnostics, apply_reliability
from app.benchmarking.statistics import calculate_statistics, quantile
from app.config import Settings
from app.financial.models import Company, Expense, FinancialStatement
from app.financial.schemas import StatementRecord
from app.financial.synthetic import CURRENT_PERIOD
from app.main import create_app

POLICY = BenchmarkPolicy(minimum_peers=3)


def company(identifier, sic="49410", source="synthetic"):
    return Company(company_id=identifier, sic_code=sic, source=source)


def statement(identifier, turnover="100", ebitda="10", **overrides):
    values = {
        "statement_id": f"{identifier}-2026", "company_id": identifier,
        "period_start": CURRENT_PERIOD[0], "period_end": CURRENT_PERIOD[1],
        "turnover": Decimal(turnover), "reported_ebitda": Decimal(ebitda), "currency": "GBP",
        "accounting_basis": "accrual", "source": "synthetic", "has_detailed_pnl": False,
    }
    return FinancialStatement(**(values | overrides))


def run_cohort(rows, companies=None, expenses=None, policy=POLICY):
    target = company("customer", source="synthetic_demo")
    target_statement = StatementRecord.model_validate(statement("customer", source="synthetic_demo"))
    return select_cohort(
        target, target_statement,
        companies if companies is not None else [company(row.company_id) for row in rows],
        rows, expenses or {}, policy,
    )


@pytest.mark.parametrize("overrides", [
    {"preferred_turnover_tolerance": "-0.1"},
    {"expanded_turnover_tolerance": "1.1"},
    {"expanded_turnover_tolerance": "0.25"},
    {"minimum_peers": 2},
    {"iqr_multiplier": "0"},
    {"iqr_multiplier": "NaN"},
    {"low_mean_sensitivity_pp": "4"},
    {"median_sensitivity_tolerance_pp": "-1"},
    {"allow_cross_sic": True},
])
def test_invalid_policy(overrides):
    with pytest.raises(ValidationError):
        BenchmarkPolicy(**overrides)


def test_policy_environment_configuration(monkeypatch):
    monkeypatch.setenv("BENCHMARK_POLICY", '{"version":"test-policy","minimum_peers":24}')
    assert Settings().benchmark_policy.minimum_peers == 24
    assert Settings().benchmark_policy.version == "test-policy"


def test_peer_matching_and_exclusion_reasons():
    rows = [
        statement("customer"),
        statement("same"), statement("loss", ebitda="-20"), statement("more"),
        statement("start", period_start=date(2025, 4, 2)),
        statement("end", period_end=date(2026, 4, 1)),
        statement("currency", currency="USD"), statement("basis", accounting_basis="cash"),
        statement("zero", turnover="0"), statement("negative", turnover="-1"),
        statement("nan", ebitda="NaN"), statement("blank", statement_id=""),
        statement("duplicate"), statement("duplicate", statement_id="dup-2"),
        statement("source", source="local"), statement("other_sic"),
        statement("non_synthetic"), statement("declared_complete", has_detailed_pnl=True),
    ]
    companies = [
        company(identifier, "49420" if identifier == "other_sic" else "49410",
                "local" if identifier == "non_synthetic" else "synthetic")
        for identifier in {row.company_id for row in rows} | {"missing_period"}
    ]
    result = run_cohort(rows, companies)
    assert [peer.statement.company_id for peer in result.selected] == ["loss", "more", "same"]
    assert result.selected[0].statement.reported_ebitda == -20
    assert result.exact_sic_population == 15
    assert result.period_compatible_population == 12
    assert result.financially_eligible_population == 3
    assert result.exclusions == {
        "customer": 1, "different_sic": 1, "non_synthetic_company": 1,
        "no_matching_period": 3, "incompatible_currency": 1, "incompatible_accounting_basis": 1,
        "nonpositive_turnover": 1, "invalid_statement": 3, "duplicate_period_statements": 1,
        "inconsistent_source": 1, "invalid_expense_detail": 1, "outside_expanded_tolerance": 0,
    }


def test_exact_tolerances_choose_preferred_and_use_all_peers_with_stable_ties():
    rows = [
        statement("z", "125"), statement("b", "75"), statement("a", "100"),
        statement("d", "110"), statement("e", "125.01"), statement("f", "50"),
        statement("g", "150"), statement("h", "150.01"), statement("i", "49.99"),
    ]
    result = run_cohort(rows)
    assert [peer.statement.company_id for peer in result.selected] == ["a", "d", "b", "z"]
    assert len(result.expanded) == 7
    assert result.tolerance == Decimal(".25")
    assert run_cohort(rows[::-1]).selected == result.selected
    assert turnover_distance(Decimal("75"), Decimal("100")) == Fraction(1, 4)
    assert turnover_distance(Decimal("150"), Decimal("100")) == Fraction(1, 2)


def test_expansion_at_exact_minimum_and_no_cross_sic_fallback():
    rows = [statement("a", "75"), statement("b", "125"), statement("c", "150")]
    result = run_cohort(rows)
    assert len(result.preferred) == POLICY.minimum_peers - 1
    assert len(result.selected) == POLICY.minimum_peers
    assert result.tolerance == Decimal(".50")
    shortage = run_cohort(rows, [company("a"), company("b"), company("c", "49420")])
    assert len(shortage.expanded) == 2
    assert shortage.selected == []
    assert shortage.tolerance is None


def test_five_digit_sic_preserves_leading_zeroes():
    target = company("customer", "01234")
    target_statement = StatementRecord.model_validate(statement("customer"))
    rows = [statement("a"), statement("b")]
    result = select_cohort(
        target, target_statement, [company("a", "01234"), company("b", "1234")], rows, {}, POLICY
    )
    assert result.exact_sic_population == 1
    assert result.exclusions["different_sic"] == 1


def test_hand_calculated_statistics_with_unequal_turnover():
    rows = [statement("a", "100", "0"), statement("b", "200", "20"),
            statement("c", "300", "60"), statement("d", "400", "120")]
    stats = calculate_statistics([StatementRecord.model_validate(row) for row in rows], POLICY)
    assert stats.mean_margin == stats.median_margin == Decimal(".15")
    assert stats.first_quartile == Decimal(".075")
    assert stats.third_quartile == Decimal(".225")
    assert stats.interquartile_range == Decimal(".15")
    assert stats.revenue_weighted_margin == Decimal(".2")
    assert stats.lower_fence == Decimal("-.15")
    assert stats.upper_fence == Decimal(".45")
    assert stats.sensitivity == "low"
    assert stats.remaining_count == 4
    assert quantile([Fraction(0), Fraction(1)], Fraction(1, 4)) == Fraction(1, 4)


def stats_of(margins, policy=POLICY):
    rows = [StatementRecord.model_validate(statement(str(index), ebitda=str(value)))
            for index, value in enumerate(margins)]
    return calculate_statistics(rows, policy)


def response_for(stats, count, policy=POLICY):
    response = BenchmarkResponse(
        statement_id="demo", period_start=CURRENT_PERIOD[0], period_end=CURRENT_PERIOD[1],
        customer_turnover=Decimal("100"), customer_ebitda=Decimal("10"), customer_margin=Decimal(".10"),
        availability="unavailable", selected_method=None, benchmark_margin=None,
        supplementary_statistics=None, selected_turnover_tolerance=None, peer_count=None,
        reliability="customer_ineligible", limitations=[], preliminary_detailed_pnl_eligible=False,
        policy_version=POLICY.version,
    )
    apply_reliability(response, CohortDiagnostics(
        tolerance=Decimal(".25"), peer_count=count, complete_pnl_count=0, statistics=stats,
    ), policy)
    return response


def test_zero_iqr_flags_only_values_outside_the_point_fence():
    constant = stats_of([10, 10, 10, 10, 10])
    assert constant.interquartile_range == 0
    assert constant.outlier_count == 0
    assert constant.mean_sensitivity_pp == 0
    stats = stats_of([10, 10, 10, 10, -50])
    assert stats.interquartile_range == 0
    assert stats.outlier_count == 1
    assert stats.mean_margin == Decimal("-.02")  # Retains the loss in the full cohort.
    assert stats.mean_without_outliers == Decimal(".1")
    assert stats.mean_sensitivity_pp == 12
    assert stats.median_sensitivity_pp == 0
    response = response_for(stats, 5)
    assert response.availability == "median_only"
    assert response.benchmark_margin == Decimal(".1")
    assert response.supplementary_statistics is None
    assert not response.preliminary_detailed_pnl_eligible


@pytest.mark.parametrize(("outlier", "sensitivity", "expected_mean"), [
    (15, "low", ".11"),
    (25, "moderate", ".13"),
])
def test_mean_selection_on_exact_sensitivity_boundaries(outlier, sensitivity, expected_mean):
    stats = stats_of([10, 10, 10, 10, outlier])
    response = response_for(stats, 5)
    assert stats.outlier_count == 1
    assert stats.sensitivity == sensitivity
    assert response.reliability == f"{sensitivity}_sensitivity"
    assert response.benchmark_margin == Decimal(expected_mean)
    assert response.supplementary_statistics.median_margin == Decimal(".1")


def test_fence_boundary_is_inclusive():
    stats = stats_of([0, 0, 0, 10, 20, 20, 50])
    assert stats.first_quartile == 0
    assert stats.upper_fence == Decimal(".5")
    assert stats.outlier_count == 0


def test_high_sensitivity_with_unstable_median_withholds_benchmark():
    stats = stats_of([0, 10, 20, 30, 40, 50, 180])
    assert stats.outlier_count == 1
    assert stats.mean_sensitivity_pp > 3
    assert stats.median_sensitivity_pp == 5
    response = response_for(stats, 7)
    assert response.availability == "unavailable"
    assert response.reliability == "unstable"
    assert response.peer_count is None
    assert Limitation.UNSTABLE_MEDIAN in response.limitations


def test_insufficient_diagnostic_cohort_and_small_primary_cohort():
    stats = stats_of([10, 10, 10, 10, -50], BenchmarkPolicy(minimum_peers=5))
    assert stats.diagnostic_status == "insufficient_remaining_peers"
    assert stats.remaining_count == 4
    assert stats.mean_sensitivity_pp is None
    assert stats.median_sensitivity_pp is None
    response = response_for(stats, 5, BenchmarkPolicy(minimum_peers=5))
    assert response.reliability == "diagnostic_unavailable"
    assert response.benchmark_margin is None
    assert response.customer_margin == Decimal(".10")
    assert stats_of([0, 10]) is None
    assert response_for(None, 2).reliability == "insufficient_peers"


def test_missing_is_distinct_from_reported_zero_and_verified_non_applicability():
    target = StatementRecord.model_validate(statement("a", has_detailed_pnl=True))
    lines = [
        Expense(expense_id=f"a-{category}", statement_id=target.statement_id, category_id=category,
                amount=Decimal("90") if category == "staff" else Decimal("0"), source="synthetic")
        for category in ["staff", "fuel", "maintenance", "insurance", "premises", "other"]
    ]
    coverage, invalid = check_expenses(target, "49410", lines)
    assert coverage.comparable and not invalid
    assert "fuel" in coverage.reported_zero
    assert "materials" in coverage.non_applicable
    missing, invalid = check_expenses(target, "49410", [line for line in lines if line.category_id != "fuel"])
    assert missing.missing == ["fuel"]
    assert "fuel" not in missing.reported_zero
    assert not missing.comparable and invalid
    unclassified, invalid = check_expenses(target, "00000", lines)
    assert not unclassified.comparable and not invalid
    assert unclassified.non_applicable == []

    result = run_cohort(
        [statement("a", has_detailed_pnl=True), statement("b"), statement("c")],
        expenses={target.statement_id: lines},
    )
    assert len(result.selected) == 3
    assert sum(peer.pnl.comparable for peer in result.selected) == 1


def test_api_rejects_disallowed_company_and_malformed_path():
    with TestClient(create_app()) as client:
        base = "/api/v1/demo/companies"
        assert client.get(f"{base}/SYN-49410-001/statements/SYN-49410-001-2026/benchmark").status_code == 404
        assert client.get(f"{base}/SME-001/statements/invalid!/benchmark").status_code == 422


def test_api_maps_database_unavailability_and_enforces_release_floor():
    error = OperationalError("SELECT 1", {}, RuntimeError("private database details"))
    app = create_app(Settings(benchmark_policy=POLICY))
    with TestClient(app) as client, patch("app.benchmarking.api.get_benchmark", side_effect=error) as get:
        response = client.get("/api/v1/demo/companies/SME-001/statements/SME-001-2026/benchmark")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database temporarily unavailable"}
    assert get.call_args.args[-1].minimum_peers == 20
