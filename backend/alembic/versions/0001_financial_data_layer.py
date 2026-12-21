"""Create the financial data layer.

Revision ID: 0001
"""

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def timestamps():
    return (
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("company_id", sa.String(64), primary_key=True),
        sa.Column("company_name", sa.String(), nullable=False),
        sa.Column("industry", sa.String(), nullable=False),
        sa.Column("sic_code", sa.String(32), nullable=False),
        sa.Column("employee_count", sa.Integer()),
        sa.Column("is_demo_customer", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("employee_count >= 0", name="ck_company_employee_count"),
    )
    op.create_index("ix_companies_sic_code", "companies", ["sic_code"])

    op.create_table(
        "financial_statements",
        sa.Column("statement_id", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("companies.company_id"), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("turnover", sa.Numeric(18, 2), nullable=False),
        sa.Column("reported_ebitda", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("accounting_basis", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("has_detailed_pnl", sa.Boolean(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("company_id", "period_start", "period_end", name="uq_statement_company_period"),
        sa.CheckConstraint("period_end >= period_start", name="ck_statement_period"),
        sa.CheckConstraint("currency = 'GBP'", name="ck_statement_currency"),
        sa.CheckConstraint("accounting_basis = 'accrual'", name="ck_statement_accounting_basis"),
        sa.CheckConstraint("turnover >= 0 AND turnover <> 'NaN'::numeric", name="ck_statement_turnover"),
        sa.CheckConstraint("reported_ebitda <> 'NaN'::numeric", name="ck_statement_ebitda"),
    )

    op.create_table(
        "expense_categories",
        sa.Column("category_id", sa.String(64), primary_key=True),
        sa.Column("display_name", sa.String(), nullable=False, unique=True),
    )
    op.create_table(
        "expense_breakdown",
        sa.Column("expense_id", sa.String(64), primary_key=True),
        sa.Column(
            "statement_id", sa.String(64), sa.ForeignKey("financial_statements.statement_id"), nullable=False
        ),
        sa.Column(
            "category_id", sa.String(64), sa.ForeignKey("expense_categories.category_id"), nullable=False
        ),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.UniqueConstraint("statement_id", "category_id", name="uq_expense_statement_category"),
        sa.CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name="ck_expense_amount"),
    )
    op.create_table(
        "business_context",
        sa.Column("context_id", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("companies.company_id"), nullable=False),
        sa.Column("context_key", sa.String(), nullable=False),
        sa.Column("context_value", JSONB(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date()),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("confirmation_status", sa.String(), nullable=False),
        *timestamps(),
        sa.UniqueConstraint("company_id", "context_key", "effective_from", name="uq_context_version"),
        sa.CheckConstraint("effective_until >= effective_from", name="ck_context_period"),
        sa.CheckConstraint("jsonb_typeof(context_value) = 'object'", name="ck_context_value"),
        sa.CheckConstraint(
            "confirmation_status IN ('unconfirmed', 'confirmed')", name="ck_context_confirmation"
        ),
        sa.CheckConstraint(
            "source <> 'synthetic_demo' OR confirmation_status = 'unconfirmed'",
            name="ck_demo_context_confirmation",
        ),
    )


def downgrade() -> None:
    if context.get_x_argument(as_dictionary=True).get("confirm_financial_drop") != "yes":
        raise RuntimeError("Financial downgrade drops data. Pass -x confirm_financial_drop=yes to confirm.")
    op.drop_table("business_context")
    op.drop_table("expense_breakdown")
    op.drop_table("expense_categories")
    op.drop_table("financial_statements")
    op.drop_index("ix_companies_sic_code", table_name="companies")
    op.drop_table("companies")
