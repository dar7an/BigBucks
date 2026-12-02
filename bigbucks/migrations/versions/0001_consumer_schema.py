"""consumer schema

Revision ID: 0001
Revises:
Create Date: 2026-12-02 21:08:01.004415
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "instruments",
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("exchange", sa.String(length=64), nullable=True),
        sa.Column("instrument_type", sa.String(length=32), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=True),
        sa.Column("sector", sa.String(length=100), nullable=True),
        sa.Column("industry", sa.String(length=100), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bars_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bars_source", sa.String(length=32), nullable=True),
        sa.PrimaryKeyConstraint("ticker", name=op.f("pk_instruments")),
    )
    op.create_table(
        "price_bars",
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("open_cents", sa.BigInteger(), nullable=True),
        sa.Column("high_cents", sa.BigInteger(), nullable=True),
        sa.Column("low_cents", sa.BigInteger(), nullable=True),
        sa.Column("close_cents", sa.BigInteger(), nullable=False),
        sa.Column("adj_close_cents", sa.BigInteger(), nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("adj_close_cents > 0", name=op.f("ck_price_bars_adj_close_positive")),
        sa.CheckConstraint("close_cents > 0", name=op.f("ck_price_bars_close_positive")),
        sa.CheckConstraint("volume >= 0", name=op.f("ck_price_bars_volume_non_negative")),
        sa.PrimaryKeyConstraint("ticker", "date", name=op.f("pk_price_bars")),
    )
    op.create_table(
        "quote_cache",
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("price_cents", sa.BigInteger(), nullable=False),
        sa.Column("previous_close_cents", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("market_state", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("price_cents > 0", name=op.f("ck_quote_cache_price_positive")),
        sa.PrimaryKeyConstraint("ticker", name=op.f("pk_quote_cache")),
    )
    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(length=400), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_rate_limits")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=True),
        sa.Column("cash_cents", sa.BigInteger(), nullable=False),
        sa.Column("starting_cash_cents", sa.BigInteger(), nullable=False),
        sa.Column("portfolio_epoch", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("cash_cents >= 0", name=op.f("ck_users_cash_non_negative")),
        sa.CheckConstraint("portfolio_epoch >= 1", name=op.f("ck_users_epoch_positive")),
        sa.CheckConstraint("starting_cash_cents > 0", name=op.f("ck_users_starting_cash_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("epoch", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=True),
        sa.Column("quantity_micros", sa.BigInteger(), nullable=True),
        sa.Column("price_cents", sa.BigInteger(), nullable=True),
        sa.Column("cash_delta_cents", sa.BigInteger(), nullable=False),
        sa.Column("cash_after_cents", sa.BigInteger(), nullable=False),
        sa.Column("cost_basis_delta_cents", sa.BigInteger(), nullable=False),
        sa.Column("realized_pnl_cents", sa.BigInteger(), nullable=True),
        sa.Column("order_mode", sa.String(length=8), nullable=True),
        sa.Column("requested_amount_cents", sa.BigInteger(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("quote_source", sa.String(length=32), nullable=True),
        sa.Column("quote_as_of", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind != 'buy' OR cash_delta_cents < 0", name=op.f("ck_ledger_entries_buy_debits")
        ),
        sa.CheckConstraint(
            "kind != 'deposit' OR cash_delta_cents > 0",
            name=op.f("ck_ledger_entries_deposit_positive"),
        ),
        sa.CheckConstraint(
            "kind != 'sell' OR cash_delta_cents >= 0", name=op.f("ck_ledger_entries_sell_credits")
        ),
        sa.CheckConstraint(
            "kind IN ('deposit', 'buy', 'sell', 'adjustment')",
            name=op.f("ck_ledger_entries_kind_valid"),
        ),
        sa.CheckConstraint(
            "kind NOT IN ('buy', 'sell') OR (ticker IS NOT NULL AND quantity_micros > 0 AND price_cents > 0)",
            name=op.f("ck_ledger_entries_trade_fields"),
        ),
        sa.CheckConstraint(
            "order_mode IS NULL OR order_mode IN ('shares', 'dollars')",
            name=op.f("ck_ledger_entries_mode"),
        ),
        sa.CheckConstraint(
            "cash_after_cents >= 0", name=op.f("ck_ledger_entries_cash_after_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ledger_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_entries")),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_ledger_user_idempotency"),
    )
    with op.batch_alter_table("ledger_entries", schema=None) as batch_op:
        batch_op.create_index("ix_ledger_user_epoch_id", ["user_id", "epoch", "id"], unique=False)
        batch_op.create_index("ix_ledger_user_ticker", ["user_id", "ticker"], unique=False)

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_password_reset_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_reset_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_password_reset_tokens_token_hash")),
    )
    with op.batch_alter_table("password_reset_tokens", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_password_reset_tokens_user_id"), ["user_id"], unique=False
        )

    op.create_table(
        "positions",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("quantity_micros", sa.BigInteger(), nullable=False),
        sa.Column("cost_cents", sa.BigInteger(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cost_cents >= 0", name=op.f("ck_positions_cost_non_negative")),
        sa.CheckConstraint("quantity_micros > 0", name=op.f("ck_positions_quantity_positive")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_positions_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "ticker", name=op.f("pk_positions")),
    )
    with op.batch_alter_table("positions", schema=None) as batch_op:
        batch_op.create_index("ix_positions_ticker", ["ticker"], unique=False)

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_user_sessions_token_hash")),
    )
    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_user_sessions_user_id"), ["user_id"], unique=False)

    _create_ledger_append_only_trigger()


def _create_ledger_append_only_trigger() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(
            """CREATE TRIGGER ledger_entries_no_update BEFORE UPDATE ON ledger_entries
               BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only'); END"""
        )
    elif dialect == "postgresql":
        op.execute(
            """CREATE FUNCTION ledger_entries_reject_update() RETURNS trigger AS $$
               BEGIN RAISE EXCEPTION 'ledger_entries is append-only'; END;
               $$ LANGUAGE plpgsql"""
        )
        op.execute(
            """CREATE TRIGGER ledger_entries_no_update BEFORE UPDATE ON ledger_entries
               FOR EACH ROW EXECUTE FUNCTION ledger_entries_reject_update()"""
        )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect in {"sqlite", "postgresql"}:
        op.execute(
            "DROP TRIGGER IF EXISTS ledger_entries_no_update"
            + (" ON ledger_entries" if dialect == "postgresql" else "")
        )
    if dialect == "postgresql":
        op.execute("DROP FUNCTION IF EXISTS ledger_entries_reject_update()")
    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_sessions_user_id"))

    op.drop_table("user_sessions")
    with op.batch_alter_table("positions", schema=None) as batch_op:
        batch_op.drop_index("ix_positions_ticker")

    op.drop_table("positions")
    with op.batch_alter_table("password_reset_tokens", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_password_reset_tokens_user_id"))

    op.drop_table("password_reset_tokens")
    with op.batch_alter_table("ledger_entries", schema=None) as batch_op:
        batch_op.drop_index("ix_ledger_user_ticker")
        batch_op.drop_index("ix_ledger_user_epoch_id")

    op.drop_table("ledger_entries")
    op.drop_table("users")
    op.drop_table("rate_limits")
    op.drop_table("quote_cache")
    op.drop_table("price_bars")
    op.drop_table("instruments")
