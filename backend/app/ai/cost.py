from decimal import Decimal

from .provider import Usage

# Standard short-context rates in USD per million tokens.
RATES = {
    "gpt-6.2-sol": (Decimal("2"), Decimal("0.10"), Decimal("10"), Decimal("5")),
    "gpt-5.4-mini": (Decimal("0.75"), Decimal("0.075"), Decimal("4.50"), Decimal("0.75")),
}


def rates_for(model: str):
    return next((rate for prefix, rate in RATES.items() if model == prefix or model.startswith(prefix + "-")), None)


def usage_cost(model: str, usage: Usage) -> Decimal | None:
    rates = rates_for(model)
    if rates is None:
        return None
    ordinary, cached, output, _ = rates
    return (
        ordinary * (usage.input_tokens - usage.cached_input_tokens)
        + cached * usage.cached_input_tokens + output * usage.output_tokens
    ) / 1_000_000
