import hashlib
import json
from collections import Counter
from typing import Any

from .schemas import Dataset, Record
from .synthetic import ASSUMPTIONS, DATASET_VERSION, INDUSTRIES
from .validation import ValidationReport, coverage_counts


class DatasetFile(Record):
    manifest: dict[str, Any]
    dataset: Dataset


def build_manifest(dataset: Dataset, seed: int, report: ValidationReport) -> dict[str, Any]:
    payload = dataset.model_dump(mode="json")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    turnover = [row.turnover for row in dataset.statements]
    return {
        "dataset_version": DATASET_VERSION,
        "random_seed": seed,
        "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "company_count": len(dataset.companies),
        "statement_count": len(dataset.statements),
        "expense_count": len(dataset.expenses),
        "context_count": len(dataset.contexts),
        "sic_distribution": dict(Counter(row.sic_code for row in dataset.companies)),
        "financial_period_distribution": dict(Counter(
            f"{row.period_start}/{row.period_end}" for row in dataset.statements
        )),
        "pnl_completeness": {
            "complete": sum(row.has_detailed_pnl for row in dataset.statements),
            "without_detail": len(report.incomplete),
        },
        "quality": {
            "validation_errors": len(report.errors),
            "statements_with_observations": len(report.unusual),
            "loss_making_statements": sum(row.reported_ebitda < 0 for row in dataset.statements),
            "zero_turnover_statements": sum(row.turnover == 0 for row in dataset.statements),
            "explicit_zero_expenses": sum(row.amount == 0 for row in dataset.expenses),
            "turnover_min": str(min(turnover)) if turnover else None,
            "turnover_max": str(max(turnover)) if turnover else None,
        },
        "demo_coverage": coverage_counts(dataset),
        "generation_assumptions": ASSUMPTIONS,
        "industry_expense_weights": {sic: industry.weights for sic, industry in INDUSTRIES.items()},
    }
