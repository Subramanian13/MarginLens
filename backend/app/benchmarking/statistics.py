from collections.abc import Sequence
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel

from app.financial.schemas import StatementRecord

from .policy import BenchmarkPolicy


class CohortStatistics(BaseModel):
    mean_margin: Decimal
    median_margin: Decimal
    first_quartile: Decimal
    third_quartile: Decimal
    interquartile_range: Decimal
    revenue_weighted_margin: Decimal
    lower_fence: Decimal
    upper_fence: Decimal
    outlier_count: int
    remaining_count: int
    mean_without_outliers: Decimal | None
    median_without_outliers: Decimal | None
    mean_sensitivity_pp: Decimal | None
    median_sensitivity_pp: Decimal | None
    sensitivity: Literal["low", "moderate", "high"] | None
    median_stable: bool | None
    diagnostic_status: Literal["available", "insufficient_remaining_peers"]


def rounded(value: Fraction, quantum: str = "0.00000001") -> Decimal:
    with localcontext() as context:
        context.prec = 50
        decimal = Decimal(value.numerator) / Decimal(value.denominator)
        return decimal.quantize(Decimal(quantum), rounding=ROUND_HALF_EVEN)


def quantile(sorted_values: Sequence[Fraction], probability: Fraction) -> Fraction:
    index = (len(sorted_values) - 1) * probability
    lower, remainder = divmod(index.numerator, index.denominator)
    if remainder == 0:
        return sorted_values[lower]
    weight = Fraction(remainder, index.denominator)
    return sorted_values[lower] + weight * (sorted_values[lower + 1] - sorted_values[lower])


def calculate_statistics(
    statements: Sequence[StatementRecord], policy: BenchmarkPolicy,
) -> CohortStatistics | None:
    return calculate_ratio_statistics(
        [(row.reported_ebitda, row.turnover) for row in statements], policy,
    )


def calculate_ratio_statistics(
    amounts: Sequence[tuple[Decimal, Decimal]], policy: BenchmarkPolicy,
) -> CohortStatistics | None:
    # The same minimum applies to the full and diagnostic samples.
    if len(amounts) < policy.minimum_peers:
        return None

    margins = sorted(Fraction(amount) / Fraction(turnover) for amount, turnover in amounts)
    mean = sum(margins) / len(margins)
    median = quantile(margins, Fraction(1, 2))
    first = quantile(margins, Fraction(1, 4))
    third = quantile(margins, Fraction(3, 4))
    iqr = third - first
    spread = Fraction(policy.iqr_multiplier) * iqr
    lower, upper = first - spread, third + spread

    # Inclusive fences also apply when IQR is zero. A constant cohort flags nothing.
    retained = [margin for margin in margins if lower <= margin <= upper]
    mean_without = median_without = mean_shift = median_shift = sensitivity = stable = None
    if len(retained) >= policy.minimum_peers:
        mean_without = sum(retained) / len(retained)
        median_without = quantile(retained, Fraction(1, 2))
        mean_shift = abs(mean - mean_without) * 100
        median_shift = abs(median - median_without) * 100
        if mean_shift <= Fraction(policy.low_mean_sensitivity_pp):
            sensitivity = "low"
        elif mean_shift <= Fraction(policy.moderate_mean_sensitivity_pp):
            sensitivity = "moderate"
        else:
            sensitivity = "high"
        stable = median_shift <= Fraction(policy.median_sensitivity_tolerance_pp)

    total_ebitda = sum(Fraction(amount) for amount, _ in amounts)
    total_turnover = sum(Fraction(turnover) for _, turnover in amounts)
    return CohortStatistics(
        mean_margin=rounded(mean),
        median_margin=rounded(median),
        first_quartile=rounded(first),
        third_quartile=rounded(third),
        interquartile_range=rounded(iqr),
        revenue_weighted_margin=rounded(total_ebitda / total_turnover),
        lower_fence=rounded(lower),
        upper_fence=rounded(upper),
        outlier_count=len(margins) - len(retained),
        remaining_count=len(retained),
        mean_without_outliers=None if mean_without is None else rounded(mean_without),
        median_without_outliers=None if median_without is None else rounded(median_without),
        mean_sensitivity_pp=None if mean_shift is None else rounded(mean_shift, "0.000001"),
        median_sensitivity_pp=None if median_shift is None else rounded(median_shift, "0.000001"),
        sensitivity=sensitivity,
        median_stable=stable,
        diagnostic_status="available" if sensitivity else "insufficient_remaining_peers",
    )
