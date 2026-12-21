from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel, BeforeValidator, ConfigDict, Field, JsonValue, StringConstraints, model_validator,
)

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

def exact_money(value: object) -> object:
    if isinstance(value, (float, bool)):
        raise ValueError("Use a decimal string, Decimal, or integer for money")
    return value


Money = Annotated[
    Decimal, Field(max_digits=18, decimal_places=2, allow_inf_nan=False), BeforeValidator(exact_money),
]
NonnegativeMoney = Annotated[Money, Field(ge=0)]


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", frozen=True)


class CompanyRecord(Record):
    company_id: Identifier
    company_name: Text
    industry: Text
    sic_code: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    employee_count: Annotated[int, Field(ge=0)] | None
    is_demo_customer: bool
    source: Text


class StatementRecord(Record):
    statement_id: Identifier
    company_id: Identifier
    period_start: date
    period_end: date
    turnover: NonnegativeMoney
    reported_ebitda: Money
    currency: Literal["GBP"]
    accounting_basis: Literal["accrual"]
    source: Text
    has_detailed_pnl: bool

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.period_end < self.period_start:
            raise ValueError("period_end precedes period_start")
        return self

    @property
    def ebitda_margin(self) -> Decimal | None:
        if self.turnover > 0:
            return self.reported_ebitda / self.turnover
        return None


class CategoryRecord(Record):
    category_id: Identifier
    display_name: Text


class ExpenseRecord(Record):
    expense_id: Identifier
    statement_id: Identifier
    category_id: Identifier
    amount: NonnegativeMoney
    source: Text


class ContextRecord(Record):
    context_id: Identifier
    company_id: Identifier
    context_key: Text
    context_value: dict[str, JsonValue]
    effective_from: date
    effective_until: date | None
    source: Text
    confirmation_status: Literal["unconfirmed", "confirmed"]

    @model_validator(mode="after")
    def validate_version(self) -> Self:
        if self.effective_until is not None and self.effective_until < self.effective_from:
            raise ValueError("effective_until precedes effective_from")
        if self.source == "synthetic_demo" and self.confirmation_status != "unconfirmed":
            raise ValueError("Synthetic demo context must be unconfirmed")
        return self


class Dataset(Record):
    companies: list[CompanyRecord]
    statements: list[StatementRecord]
    categories: list[CategoryRecord]
    expenses: list[ExpenseRecord]
    contexts: list[ContextRecord]
