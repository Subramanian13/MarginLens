"""Store sanitised prototype request telemetry."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "request_traces",
        sa.Column("request_id", sa.Uuid, primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_type", sa.String(32), nullable=False),
        sa.Column("company_id", sa.String(64)),
        sa.Column("statement_id", sa.String(64)),
        sa.Column("model", sa.String(120)),
        sa.Column("reviewer_model", sa.String(120)),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("failure_category", sa.String(80)),
        sa.Column("duration_ms", sa.Integer, nullable=False),
        sa.Column("generation_ms", sa.Integer),
        sa.Column("review_ms", sa.Integer),
        sa.Column("correction_ms", sa.Integer),
        sa.Column("tool_ms", sa.Integer),
        sa.Column("generation_rounds", sa.Integer, nullable=False),
        sa.Column("provider_calls", sa.Integer, nullable=False),
        sa.Column("usage_reports", sa.Integer, nullable=False),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("cached_input_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.Column("estimated_cost_usd", sa.Numeric(16, 8)),
        sa.Column("cost_complete", sa.Boolean, nullable=False),
        sa.Column("initial_validation", sa.String(20)),
        sa.Column("final_validation", sa.String(20)),
        sa.Column("semantic_review", sa.String(24)),
        sa.Column("review_stages", JSONB, nullable=False),
        sa.Column("correction_outcome", sa.String(20)),
        sa.Column("memory_outcome", sa.String(32)),
        sa.Column("memory_items", sa.Integer),
        sa.Column("tools", JSONB, nullable=False),
    )
    op.create_index("ix_request_traces_started_at", "request_traces", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_request_traces_started_at", table_name="request_traces")
    op.drop_table("request_traces")
