import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.financial.cli import read_dataset
from app.financial.manifest import DatasetFile, build_manifest
from app.financial.schemas import Dataset, ExpenseRecord, StatementRecord
from app.financial.synthetic import DEFAULT_SEED, generate
from app.financial.validation import coverage_counts, validate, validate_synthetic


@pytest.fixture(scope="module")
def dataset():
    return generate()


def test_reproducible_generation_and_manifest(dataset):
    duplicate = generate(DEFAULT_SEED)
    other = generate(DEFAULT_SEED + 1)
    expected = build_manifest(dataset, DEFAULT_SEED, validate(dataset))
    assert dataset.model_dump_json() == duplicate.model_dump_json()
    assert expected == build_manifest(duplicate, DEFAULT_SEED, validate(duplicate))
    assert expected["sha256"] != build_manifest(other, DEFAULT_SEED + 1, validate(other))["sha256"]
    assert validate_synthetic(other).errors == []


def test_manifest_rejects_modified_checksum(dataset, tmp_path):
    path = tmp_path / "synthetic.json"
    manifest = build_manifest(dataset, DEFAULT_SEED, validate(dataset))
    artifact = DatasetFile(manifest=manifest, dataset=dataset)
    path.write_text(artifact.model_dump_json(), encoding="utf-8")
    assert read_dataset(str(path)) == artifact

    data = json.loads(path.read_text(encoding="utf-8"))
    data["dataset"]["companies"][-1]["company_name"] = "Changed"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        read_dataset(str(path))


def test_population_and_periods(dataset):
    assert len(dataset.companies) == 500
    assert Counter(row.sic_code for row in dataset.companies) == {
        "49410": 180, "49420": 70, "49320": 50, "41202": 100, "43210": 96, "43991": 4,
    }
    assert Counter(row.period_end for row in dataset.statements) == {
        date(2026, 3, 31): 500, date(2025, 3, 31): 497,
    }
    assert validate_synthetic(dataset).errors == []


def test_every_complete_statement_reconciles_to_penny(dataset):
    amounts = defaultdict(list)
    for line in dataset.expenses:
        assert isinstance(line.amount, Decimal)
        assert line.amount == line.amount.quantize(Decimal("0.01"))
        amounts[line.statement_id].append(line.amount)
    for row in dataset.statements:
        if row.has_detailed_pnl:
            assert row.statement_id in amounts
            assert row.turnover - sum(amounts[row.statement_id]) == row.reported_ebitda
        else:
            assert row.statement_id not in amounts


def test_atlas_demo_profile(dataset):
    company = next(row for row in dataset.companies if row.company_id == "SME-001")
    statement = next(row for row in dataset.statements if row.company_id == company.company_id)
    assert (company.company_name, company.employee_count, company.sic_code) == ("Atlas Transport Ltd", 25, "49410")
    assert (statement.period_start, statement.period_end) == (date(2025, 4, 1), date(2026, 3, 31))
    assert (statement.turnover, statement.reported_ebitda, statement.ebitda_margin) == (2_000_000, 240_000, Decimal(".12"))
    assert {row.category_id: row.amount for row in dataset.expenses if row.statement_id == statement.statement_id} == {
        "staff": 640_000, "fuel": 360_000, "maintenance": 160_000, "insurance": 100_000,
        "premises": 120_000, "other": 380_000,
    }
    contexts = [row for row in dataset.contexts if row.company_id == company.company_id]
    assert all((row.source, row.confirmation_status) == ("synthetic_demo", "unconfirmed") for row in contexts)
    assert {row.context_key: row.context_value["value"] for row in contexts} == {
        "fleet_size": 20, "vehicle_ownership": "owned", "driver_employment_model": "directly employed",
        "fuel_procurement_model": "unknown",
    }


def test_oakfield_margin_exists_without_expense_breakdown(dataset):
    row = next(row for row in dataset.statements if row.company_id == "SME-002")
    assert (row.turnover, row.reported_ebitda, row.ebitda_margin) == (3_000_000, 300_000, Decimal(".10"))
    assert not row.has_detailed_pnl
    assert all(line.statement_id != row.statement_id for line in dataset.expenses)
    assert row.statement_id in validate(dataset).incomplete
    assert any(line.amount == Decimal("0.00") for line in dataset.expenses)


def test_summit_sic_population_and_financials(dataset):
    companies = [row for row in dataset.companies if row.sic_code == "43991"]
    assert len(companies) == 4
    row = next(row for row in dataset.statements if row.company_id == "SME-003")
    assert (row.turnover, row.reported_ebitda, row.ebitda_margin) == (800_000, 112_000, Decimal(".14"))
    assert row.has_detailed_pnl
    assert sum(line.amount for line in dataset.expenses if line.statement_id == row.statement_id) == 688_000


@pytest.mark.parametrize(("sic", "min_turnover", "max_turnover", "demo_id"), [
    ("49410", 1_000_000, 3_000_000, "SME-001"),
    ("41202", 1_500_000, 4_500_000, "SME-002"),
])
def test_coverage_in_exact_sic_period_and_turnover_band(dataset, sic, min_turnover, max_turnover, demo_id):
    eligible_ids = {row.company_id for row in dataset.companies if row.sic_code == sic and row.company_id != demo_id}
    count = sum(
        row.company_id in eligible_ids and row.period_start == date(2025, 4, 1)
        and row.period_end == date(2026, 3, 31) and min_turnover <= row.turnover <= max_turnover
        and row.has_detailed_pnl
        for row in dataset.statements
    )
    assert count >= 35
    assert coverage_counts(dataset)[demo_id] == count


def test_negative_ebitda_and_extreme_turnover_are_retained(dataset):
    row = next(row for row in dataset.statements if row.turnover == 45_000_000 and row.reported_ebitda < 0)
    report = validate(dataset)
    assert row.ebitda_margin == Decimal("-.65")
    assert row.statement_id in report.unusual
    assert report.errors == []


def test_zero_turnover_has_no_margin(dataset):
    values = dataset.statements[1].model_dump()
    row = StatementRecord.model_validate(values | {"turnover": 0, "reported_ebitda": 0})
    subset = Dataset(
        companies=[dataset.companies[1]], statements=[row], categories=[], expenses=[], contexts=[],
    )
    report = validate(subset)
    assert row.ebitda_margin is None
    assert row.statement_id in report.unusual
    assert report.errors == []


@pytest.mark.parametrize("changes", [
    {"period_start": date(2028, 1, 1)},
    {"currency": "USD"},
    {"accounting_basis": "cash"},
    {"turnover": -1},
    {"turnover": "1.001"},
    {"reported_ebitda": "NaN"},
    {"reported_ebitda": 0.1},
    {"statement_id": " "},
])
def test_invalid_statement_fields(dataset, changes):
    with pytest.raises(ValidationError):
        StatementRecord.model_validate(dataset.statements[0].model_dump() | changes)


def test_expense_schema_rejects_float_and_preserves_explicit_zero(dataset):
    values = dataset.expenses[0].model_dump()
    with pytest.raises(ValidationError):
        ExpenseRecord.model_validate(values | {"amount": 0.1})
    assert ExpenseRecord.model_validate(values | {"amount": "0.00"}).amount == Decimal("0.00")


def test_duplicate_and_invalid_references(dataset):
    statement = dataset.statements[0]
    line = dataset.expenses[0]
    invalid = dataset.model_copy(update={
        "statements": dataset.statements + [
            statement.model_copy(update={"statement_id": "duplicate-period"}),
            statement.model_copy(update={"statement_id": "orphan", "company_id": "unknown"}),
        ],
        "expenses": dataset.expenses + [
            line.model_copy(update={"expense_id": "duplicate-category"}),
            line.model_copy(update={"expense_id": "orphan", "statement_id": "unknown"}),
        ],
    })
    errors = validate(invalid).errors
    assert any("Duplicate company period" in error for error in errors)
    assert any("Duplicate statement expense category" in error for error in errors)
    assert any("unknown company" in error for error in errors)
    assert any("unknown statement or expense category" in error for error in errors)


def test_complete_pnl_requires_categories_even_when_missing_expense_was_zero(dataset):
    line = next(line for line in dataset.expenses if line.amount == 0)
    damaged = dataset.model_copy(update={
        "expenses": [row for row in dataset.expenses if row.expense_id != line.expense_id],
    })
    assert f"{line.statement_id}: missing required expense categories for complete P&L" in validate(damaged).errors


def test_unreconciled_complete_pnl_is_invalid(dataset):
    first = dataset.expenses[0].model_copy(update={"amount": dataset.expenses[0].amount + Decimal(".01")})
    damaged = dataset.model_copy(update={"expenses": [first, *dataset.expenses[1:]]})
    assert f"{first.statement_id}: operating expenses do not reconcile to EBITDA" in validate(damaged).errors
