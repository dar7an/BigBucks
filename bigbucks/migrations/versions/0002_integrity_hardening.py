"""quote metadata, search cache, and corporate-action flags

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02 23:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("quote_cache", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("latency", sa.String(length=16), server_default="unknown", nullable=False)
        )
        batch_op.add_column(
            sa.Column("time_basis", sa.String(length=32), server_default="unknown", nullable=False)
        )

    op.create_table(
        "search_cache",
        sa.Column("query", sa.String(length=100), nullable=False),
        sa.Column("results_json", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("query", name=op.f("pk_search_cache")),
    )

    with op.batch_alter_table("instruments", schema=None) as batch_op:
        batch_op.add_column(sa.Column("corporate_action_event_date", sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column("corporate_action_flagged_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("corporate_action_reason", sa.String(length=200), nullable=True)
        )

    # Reset links move bearer tokens from query strings to URL fragments, and
    # throttle keys become keyed hashes. Existing tokens/counters are transient;
    # invalidate them so no query-string token or plaintext email key remains.
    op.execute(sa.text("DELETE FROM password_reset_tokens"))
    op.execute(sa.text("DELETE FROM rate_limits"))
    # Cached quotes/instrument metadata predate tradability proof and quote semantics.
    op.execute(sa.text("DELETE FROM quote_cache"))
    op.execute(sa.text("DELETE FROM instruments"))


def downgrade() -> None:
    with op.batch_alter_table("instruments", schema=None) as batch_op:
        batch_op.drop_column("corporate_action_reason")
        batch_op.drop_column("corporate_action_flagged_at")
        batch_op.drop_column("corporate_action_event_date")

    op.drop_table("search_cache")

    with op.batch_alter_table("quote_cache", schema=None) as batch_op:
        batch_op.drop_column("time_basis")
        batch_op.drop_column("latency")
