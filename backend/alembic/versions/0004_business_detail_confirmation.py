"""Record confirmation separately from correction in business context history."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_context_revision_kind", "business_context", type_="check")
    op.create_check_constraint(
        "ck_context_revision_kind", "business_context",
        "revision_kind IN ('recorded', 'change', 'correction', 'confirmation')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_context_revision_kind", "business_context", type_="check")
    op.create_check_constraint(
        "ck_context_revision_kind", "business_context",
        "revision_kind IN ('recorded', 'change', 'correction')",
    )
