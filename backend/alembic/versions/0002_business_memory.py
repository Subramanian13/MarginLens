"""Version business context and isolate pending confirmation proposals."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

CONTEXT_CHECKS = {
    "ck_context_undated": "effective_from IS NOT NULL OR effective_until IS NULL",
    "ck_context_closed_on": (
        "closed_on IS NULL OR (effective_from IS NOT NULL AND closed_on >= effective_from AND "
        "(effective_until IS NULL OR closed_on <= effective_until))"
    ),
    "ck_context_state": "state IN ('active', 'corrected', 'withdrawn')",
    "ck_context_revision_kind": "revision_kind IN ('recorded', 'change', 'correction')",
    "ck_context_customer_confirmation": "source <> 'customer_reported' OR confirmation_status = 'confirmed'",
}


def upgrade() -> None:
    op.add_column("business_context", sa.Column("state", sa.String(16), nullable=False, server_default="active"))
    op.add_column("business_context", sa.Column("revision_kind", sa.String(16), nullable=False, server_default="recorded"))
    op.add_column("business_context", sa.Column("closed_on", sa.Date()))
    op.add_column("business_context", sa.Column("supersedes_id", sa.String(64)))
    op.create_foreign_key(
        "business_context_supersedes_id_fkey", "business_context", "business_context", ["supersedes_id"], ["context_id"],
    )
    op.alter_column("business_context", "effective_from", existing_type=sa.Date(), nullable=True)
    op.drop_constraint("uq_context_version", "business_context", type_="unique")
    op.create_index(
        "uq_context_active_start", "business_context", ["company_id", "context_key", "effective_from"],
        unique=True, postgresql_where=sa.text("state = 'active'"), postgresql_nulls_not_distinct=True,
    )
    for name, condition in CONTEXT_CHECKS.items():
        op.create_check_constraint(name, "business_context", condition)
    op.create_table(
        "business_context_proposals",
        sa.Column("proposal_id", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("companies.company_id"), nullable=False),
        sa.Column("statement_id", sa.String(64), sa.ForeignKey("financial_statements.statement_id")),
        sa.Column("source_message_ref", sa.String(64), nullable=False),
        sa.Column("context_key", sa.String(64), nullable=False),
        sa.Column("candidate", JSONB(), nullable=False),
        sa.Column("baseline_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_context_id", sa.String(64), sa.ForeignKey("business_context.context_id")),
        sa.Column("confirmed_context_id", sa.String(64), sa.ForeignKey("business_context.context_id")),
        sa.Column("decision_hash", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'confirmed', 'rejected')", name="ck_context_proposal_status"),
        sa.CheckConstraint("jsonb_typeof(candidate) = 'object'", name="ck_context_proposal_candidate"),
        sa.CheckConstraint(
            "(status = 'confirmed') = (confirmed_context_id IS NOT NULL AND decision_hash IS NOT NULL)",
            name="ck_context_proposal_decision",
        ),
    )
    op.create_index("ix_context_proposals_company_status", "business_context_proposals", ["company_id", "status"])


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM business_context_proposals)
                OR EXISTS (SELECT 1 FROM business_context WHERE
                    source = 'customer_reported' OR state <> 'active' OR closed_on IS NOT NULL
                    OR supersedes_id IS NOT NULL OR effective_from IS NULL)
            THEN RAISE EXCEPTION 'Cannot downgrade populated business memory without losing history';
            END IF;
        END $$;
    """)
    op.drop_index("ix_context_proposals_company_status", table_name="business_context_proposals")
    op.drop_table("business_context_proposals")
    for name in CONTEXT_CHECKS:
        op.drop_constraint(name, "business_context", type_="check")
    op.drop_index("uq_context_active_start", table_name="business_context")
    op.create_unique_constraint("uq_context_version", "business_context", ["company_id", "context_key", "effective_from"])
    op.alter_column("business_context", "effective_from", existing_type=sa.Date(), nullable=False)
    op.drop_constraint("business_context_supersedes_id_fkey", "business_context", type_="foreignkey")
    for column in ("supersedes_id", "closed_on", "revision_kind", "state"):
        op.drop_column("business_context", column)
