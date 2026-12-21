from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel

from app.financial.schemas import StatementRecord
from app.financial.taxonomy import CATEGORIES

from .cohort import Peer, PnlCoverage
from .policy import BenchmarkPolicy
from .schemas import Limitation
from .statistics import CohortStatistics, calculate_ratio_statistics, rounded

ExpenseOrder = Literal["absolute", "positive", "relative", "amount"]
ExpenseFilter = Literal["all", "above", "below", "equal"]
ExpenseStatus = Literal["observed_positive", "observed_zero", "verified_non_applicable"]


class ExpenseBenchmark(BaseModel):
    category_id: str
    display_name: str
    customer_status: ExpenseStatus
    customer_amount: Decimal
    customer_ratio: Decimal
    peer_mean_ratio: Decimal
    peer_median_ratio: Decimal
    peer_first_quartile: Decimal
    peer_third_quartile: Decimal
    peer_iqr: Decimal
    contribution: Decimal
    absolute_ratio_difference: Decimal
    relative_difference: Decimal | None
    monetary_equivalent: Decimal
    reliability: Literal["low", "moderate"]


class WaterfallStep(BaseModel):
    category_id: str
    start_margin: Decimal
    contribution: Decimal
    end_margin: Decimal


class AttributionTotals(BaseModel):
    customer_margin: Decimal
    peer_margin: Decimal
    net_gap: Decimal
    positive_contributions: Decimal
    negative_contributions: Decimal
    monetary_equivalent: Decimal
    reconciliation_residual: Decimal
    waterfall: list[WaterfallStep]


@dataclass(frozen=True)
class Attribution:
    expenses: list[ExpenseBenchmark]
    totals: AttributionTotals
    peer_ratios: dict[str, Fraction]


@dataclass(frozen=True)
class AttributionAttempt:
    attribution: Attribution | None
    diagnostics: dict[str, CohortStatistics]
    limitation: Limitation | None


def expense_contribution(customer_amount: Decimal, turnover: Decimal, peer_ratio: Fraction) -> Fraction:
    return Fraction(customer_amount) / Fraction(turnover) - peer_ratio


def build_totals(
    record: StatementRecord, peer_margin: Fraction, contributions: dict[str, Fraction],
) -> AttributionTotals | None:
    customer_margin = Fraction(record.reported_ebitda) / Fraction(record.turnover)
    gap = peer_margin - customer_margin
    residual = gap - sum(contributions.values())
    # Exact fractions from Decimal amounts permit a reconciliation tolerance of zero.
    if residual != 0:
        return None

    cursor = customer_margin
    steps = []
    for category_id in sorted(contributions, key=lambda key: (-abs(contributions[key]), key)):
        start = rounded(cursor)
        cursor += contributions[category_id]
        end = rounded(cursor)
        steps.append(WaterfallStep(
            category_id=category_id, start_margin=start, contribution=end - start, end_margin=end,
        ))
    return AttributionTotals(
        customer_margin=rounded(customer_margin), peer_margin=rounded(peer_margin), net_gap=rounded(gap),
        positive_contributions=rounded(sum((value for value in contributions.values() if value > 0), Fraction())),
        negative_contributions=rounded(sum((value for value in contributions.values() if value < 0), Fraction())),
        monetary_equivalent=rounded(gap * Fraction(record.turnover), "0.01"),
        reconciliation_residual=rounded(residual), waterfall=steps,
    )


def evaluate_attribution(
    record: StatementRecord, customer: PnlCoverage, peers: list[Peer],
    mean_statistics: CohortStatistics | None, policy: BenchmarkPolicy,
) -> AttributionAttempt:
    customer_amounts = customer.exhaustive_amounts()
    peer_amounts = [peer.pnl.exhaustive_amounts() for peer in peers]
    if customer_amounts is None or set(customer_amounts) != set(CATEGORIES) or any(
        amounts is None or amounts.keys() != customer_amounts.keys() for amounts in peer_amounts
    ):
        return AttributionAttempt(None, {}, Limitation.PNL_INCOMPARABLE)

    diagnostics = {}
    peer_ratios = {}
    for category_id in CATEGORIES:
        paired = [(amounts[category_id], peer.statement.turnover)
                  for peer, amounts in zip(peers, peer_amounts, strict=True)]
        stats = calculate_ratio_statistics(paired, policy)
        if stats is not None:
            diagnostics[category_id] = stats
        if peers:
            peer_ratios[category_id] = sum(Fraction(amount) / Fraction(turnover) for amount, turnover in paired) / len(peers)

    if (
        mean_statistics is None or mean_statistics.sensitivity not in ("low", "moderate")
        or len(diagnostics) != len(CATEGORIES)
        or any(stats.sensitivity not in ("low", "moderate") for stats in diagnostics.values())
    ):
        return AttributionAttempt(None, diagnostics, Limitation.PNL_UNRELIABLE)

    contributions = {
        category_id: expense_contribution(amount, record.turnover, peer_ratios[category_id])
        for category_id, amount in customer_amounts.items()
    }
    peer_margin = sum(Fraction(peer.statement.reported_ebitda) / Fraction(peer.statement.turnover)
                      for peer in peers) / len(peers)
    totals = build_totals(record, peer_margin, contributions)
    if totals is None:
        return AttributionAttempt(None, diagnostics, Limitation.PNL_RECONCILIATION_FAILED)

    expenses = []
    for category_id, display_name in CATEGORIES.items():
        stats = diagnostics[category_id]
        amount = customer_amounts[category_id]
        ratio = Fraction(amount) / Fraction(record.turnover)
        peer_ratio = peer_ratios[category_id]
        contribution = contributions[category_id]
        status: ExpenseStatus = "observed_positive"
        if category_id in customer.non_applicable:
            status = "verified_non_applicable"
        elif amount == 0:
            status = "observed_zero"
        expenses.append(ExpenseBenchmark(
            category_id=category_id, display_name=display_name, customer_status=status, customer_amount=amount,
            customer_ratio=rounded(ratio), peer_mean_ratio=stats.mean_margin, peer_median_ratio=stats.median_margin,
            peer_first_quartile=stats.first_quartile, peer_third_quartile=stats.third_quartile,
            peer_iqr=stats.interquartile_range, contribution=rounded(contribution),
            absolute_ratio_difference=rounded(abs(contribution)),
            relative_difference=rounded(ratio / peer_ratio - 1) if peer_ratio else None,
            monetary_equivalent=rounded(contribution * Fraction(record.turnover), "0.01"),
            reliability=stats.sensitivity,
        ))
    return AttributionAttempt(Attribution(expenses, totals, peer_ratios), diagnostics, None)


def ranked_expenses(
    attribution: Attribution, turnover: Decimal, order: ExpenseOrder, category_filter: ExpenseFilter,
) -> list[ExpenseBenchmark]:
    ranked = []
    for row in attribution.expenses:
        peer_ratio = attribution.peer_ratios[row.category_id]
        contribution = expense_contribution(row.customer_amount, turnover, peer_ratio)
        if (
            (category_filter == "above" and contribution <= 0)
            or (category_filter == "below" and contribution >= 0)
            or (category_filter == "equal" and contribution != 0)
        ):
            continue
        relative = contribution / peer_ratio if peer_ratio else None
        value = {
            "absolute": abs(contribution), "positive": contribution,
            "relative": relative, "amount": Fraction(row.customer_amount),
        }[order]
        ranked.append(((value is None, -(value or 0), row.category_id), row))
    return [row for _, row in sorted(ranked, key=lambda item: item[0])]
