from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Limitation(StrEnum):
    CUSTOMER_INELIGIBLE = "CUSTOMER_FINANCIALLY_INELIGIBLE"
    UNSUPPORTED_SIC = "CUSTOMER_SIC_UNSUPPORTED"
    INSUFFICIENT_PEERS = "INSUFFICIENT_ELIGIBLE_PEERS"
    EXPANDED_TOLERANCE = "EXPANDED_TURNOVER_TOLERANCE"
    MODERATE_SENSITIVITY = "MEAN_SENSITIVITY_MODERATE"
    HIGH_SENSITIVITY = "MEAN_SENSITIVITY_HIGH"
    UNSTABLE_MEDIAN = "MEDIAN_SENSITIVITY_EXCEEDS_TOLERANCE"
    DIAGNOSTIC_UNAVAILABLE = "SENSITIVITY_DIAGNOSTIC_UNAVAILABLE"
    PNL_MISSING = "CUSTOMER_PNL_UNAVAILABLE"
    PNL_INCOMPARABLE = "CUSTOMER_PNL_INCOMPARABLE"
    PNL_INSUFFICIENT = "COMPLETE_PNL_COHORT_INSUFFICIENT"
    PNL_REQUIRES_MEAN = "PNL_REQUIRES_MEAN_BENCHMARK"
    EXPENSE_MODERATE_SENSITIVITY = "EXPENSE_SENSITIVITY_MODERATE"
    PNL_UNRELIABLE = "COMPLETE_PNL_COHORT_UNRELIABLE"
    PNL_RECONCILIATION_FAILED = "ATTRIBUTION_RECONCILIATION_FAILED"


Reliability = Literal[
    "low_sensitivity", "moderate_sensitivity", "median_fallback",
    "customer_ineligible", "insufficient_peers", "diagnostic_unavailable", "unstable",
]


class SupplementaryStatistics(BaseModel):
    median_margin: Decimal
    first_quartile: Decimal
    third_quartile: Decimal
    interquartile_range: Decimal


Capability = Literal["full_attribution", "margin_only", "unavailable"]


class BenchmarkResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement_id: str
    period_start: date
    period_end: date
    customer_turnover: Decimal | None
    customer_ebitda: Decimal | None
    customer_margin: Decimal | None
    availability: Literal["mean_available", "median_only", "unavailable"]
    selected_method: Literal["arithmetic_mean", "median"] | None
    benchmark_margin: Decimal | None
    supplementary_statistics: SupplementaryStatistics | None
    selected_turnover_tolerance: Decimal | None
    peer_count: int | None
    reliability: Reliability
    limitations: list[Limitation]
    preliminary_detailed_pnl_eligible: bool
    capability: Capability = "unavailable"
    policy_version: str
    minimum_peer_count: int = 20
    margin_gap: Decimal | None = None
    manual_simulation_available: bool = False
