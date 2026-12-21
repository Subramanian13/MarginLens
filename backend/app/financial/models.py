from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Company(Timestamps, Base):
    __tablename__ = "companies"
    __table_args__ = (CheckConstraint("employee_count >= 0", name="ck_company_employee_count"),)

    company_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_name: Mapped[str]
    industry: Mapped[str]
    sic_code: Mapped[str] = mapped_column(String(32), index=True)
    employee_count: Mapped[int | None]
    is_demo_customer: Mapped[bool]
    source: Mapped[str]


class FinancialStatement(Timestamps, Base):
    __tablename__ = "financial_statements"
    __table_args__ = (
        UniqueConstraint("company_id", "period_start", "period_end", name="uq_statement_company_period"),
        CheckConstraint("period_end >= period_start", name="ck_statement_period"),
        CheckConstraint("currency = 'GBP'", name="ck_statement_currency"),
        CheckConstraint("accounting_basis = 'accrual'", name="ck_statement_accounting_basis"),
        CheckConstraint("turnover >= 0 AND turnover <> 'NaN'::numeric", name="ck_statement_turnover"),
        CheckConstraint("reported_ebitda <> 'NaN'::numeric", name="ck_statement_ebitda"),
    )

    statement_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.company_id"))
    period_start: Mapped[date]
    period_end: Mapped[date]
    turnover: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    reported_ebitda: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    accounting_basis: Mapped[str]
    source: Mapped[str]
    has_detailed_pnl: Mapped[bool]


class ExpenseCategory(Base):
    __tablename__ = "expense_categories"

    category_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(unique=True)


class Expense(Base):
    __tablename__ = "expense_breakdown"
    __table_args__ = (
        UniqueConstraint("statement_id", "category_id", name="uq_expense_statement_category"),
        CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name="ck_expense_amount"),
    )

    expense_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    statement_id: Mapped[str] = mapped_column(ForeignKey("financial_statements.statement_id"))
    category_id: Mapped[str] = mapped_column(ForeignKey("expense_categories.category_id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    source: Mapped[str]


class BusinessContext(Timestamps, Base):
    __tablename__ = "business_context"
    __table_args__ = (
        Index(
            "uq_context_active_start", "company_id", "context_key", "effective_from",
            unique=True, postgresql_where=text("state = 'active'"), postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("effective_from IS NOT NULL OR effective_until IS NULL", name="ck_context_undated"),
        CheckConstraint(
            "closed_on IS NULL OR (effective_from IS NOT NULL AND closed_on >= effective_from AND "
            "(effective_until IS NULL OR closed_on <= effective_until))", name="ck_context_closed_on",
        ),
        CheckConstraint("state IN ('active', 'corrected', 'withdrawn')", name="ck_context_state"),
        CheckConstraint("revision_kind IN ('recorded', 'change', 'correction', 'confirmation')", name="ck_context_revision_kind"),
        CheckConstraint(
            "source <> 'customer_reported' OR confirmation_status = 'confirmed'",
            name="ck_context_customer_confirmation",
        ),
        CheckConstraint("effective_until >= effective_from", name="ck_context_period"),
        CheckConstraint("jsonb_typeof(context_value) = 'object'", name="ck_context_value"),
        CheckConstraint(
            "confirmation_status IN ('unconfirmed', 'confirmed')", name="ck_context_confirmation"
        ),
        CheckConstraint(
            "source <> 'synthetic_demo' OR confirmation_status = 'unconfirmed'",
            name="ck_demo_context_confirmation",
        ),
    )

    context_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.company_id"))
    context_key: Mapped[str]
    context_value: Mapped[dict] = mapped_column(JSONB)
    effective_from: Mapped[date | None]
    effective_until: Mapped[date | None]
    source: Mapped[str]
    confirmation_status: Mapped[str]

    state: Mapped[str] = mapped_column(String(16), server_default="active")
    revision_kind: Mapped[str] = mapped_column(String(16), server_default="recorded")
    closed_on: Mapped[date | None]
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("business_context.context_id"))

    @property
    def applicable_until(self) -> date | None:
        return self.closed_on if self.closed_on is not None else self.effective_until


class BusinessContextProposal(Timestamps, Base):
    __tablename__ = "business_context_proposals"
    __table_args__ = (
        Index("ix_context_proposals_company_status", "company_id", "status"),
        CheckConstraint("status IN ('pending', 'confirmed', 'rejected')", name="ck_context_proposal_status"),
        CheckConstraint("jsonb_typeof(candidate) = 'object'", name="ck_context_proposal_candidate"),
        CheckConstraint(
            "(status = 'confirmed') = (confirmed_context_id IS NOT NULL AND decision_hash IS NOT NULL)",
            name="ck_context_proposal_decision",
        ),
    )

    proposal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.company_id"))
    statement_id: Mapped[str | None] = mapped_column(ForeignKey("financial_statements.statement_id"))
    source_message_ref: Mapped[str] = mapped_column(String(64))
    context_key: Mapped[str] = mapped_column(String(64))
    candidate: Mapped[dict] = mapped_column(JSONB)
    baseline_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    target_context_id: Mapped[str | None] = mapped_column(ForeignKey("business_context.context_id"))
    confirmed_context_id: Mapped[str | None] = mapped_column(ForeignKey("business_context.context_id"))
    decision_hash: Mapped[str | None] = mapped_column(String(64))
