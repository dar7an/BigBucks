"""SQLAlchemy ORM models. Money is integer cents; quantity is integer micro-shares."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    TypeDecorator,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# SQLite only auto-increments INTEGER PRIMARY KEY columns.
BigId = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC datetimes on every backend (SQLite stores naive values)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed; use UTC-aware values.")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("cash_cents >= 0", name="cash_non_negative"),
        CheckConstraint("starting_cash_cents > 0", name="starting_cash_positive"),
        CheckConstraint("portfolio_epoch >= 1", name="epoch_positive"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(80))
    cash_cents: Mapped[int] = mapped_column(BigInteger)
    starting_cash_cents: Mapped[int] = mapped_column(BigInteger)
    portfolio_epoch: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class UserSession(Base):
    """Server-side session record. The cookie holds a random token; only its hash is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


LEDGER_KINDS = ("deposit", "buy", "sell", "adjustment")


class LedgerEntry(Base):
    """Append-only cash and position journal. Rows are never updated."""

    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("kind IN ('deposit', 'buy', 'sell', 'adjustment')", name="kind_valid"),
        CheckConstraint("cash_after_cents >= 0", name="cash_after_non_negative"),
        CheckConstraint(
            "kind NOT IN ('buy', 'sell') OR (ticker IS NOT NULL AND quantity_micros > 0 "
            "AND price_cents > 0)",
            name="trade_fields",
        ),
        CheckConstraint("kind != 'deposit' OR cash_delta_cents > 0", name="deposit_positive"),
        CheckConstraint("kind != 'buy' OR cash_delta_cents < 0", name="buy_debits"),
        CheckConstraint("kind != 'sell' OR cash_delta_cents >= 0", name="sell_credits"),
        CheckConstraint("order_mode IS NULL OR order_mode IN ('shares', 'dollars')", name="mode"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_ledger_user_idempotency"),
        Index("ix_ledger_user_epoch_id", "user_id", "epoch", "id"),
        Index("ix_ledger_user_ticker", "user_id", "ticker"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    epoch: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    ticker: Mapped[str | None] = mapped_column(String(16))
    quantity_micros: Mapped[int | None] = mapped_column(BigInteger)
    price_cents: Mapped[int | None] = mapped_column(BigInteger)
    cash_delta_cents: Mapped[int] = mapped_column(BigInteger)
    cash_after_cents: Mapped[int] = mapped_column(BigInteger)
    cost_basis_delta_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    realized_pnl_cents: Mapped[int | None] = mapped_column(BigInteger)
    order_mode: Mapped[str | None] = mapped_column(String(8))
    requested_amount_cents: Mapped[int | None] = mapped_column(BigInteger)
    idempotency_key: Mapped[str | None] = mapped_column(String(64))
    quote_source: Mapped[str | None] = mapped_column(String(32))
    quote_as_of: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


@event.listens_for(LedgerEntry, "before_update")
def _ledger_is_append_only(_mapper: Any, _conn: Any, _target: LedgerEntry) -> None:
    raise RuntimeError("ledger_entries is append-only")


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        CheckConstraint("quantity_micros > 0", name="quantity_positive"),
        CheckConstraint("cost_cents >= 0", name="cost_non_negative"),
        Index("ix_positions_ticker", "ticker"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    quantity_micros: Mapped[int] = mapped_column(BigInteger)
    cost_cents: Mapped[int] = mapped_column(BigInteger)
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Instrument(Base):
    __tablename__ = "instruments"

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(200))
    exchange: Mapped[str | None] = mapped_column(String(64))
    instrument_type: Mapped[str | None] = mapped_column(String(32))
    currency: Mapped[str | None] = mapped_column(String(8))
    sector: Mapped[str | None] = mapped_column(String(100))
    industry: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str | None] = mapped_column(String(32))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    bars_refreshed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    bars_source: Mapped[str | None] = mapped_column(String(32))
    corporate_action_event_date: Mapped[date | None] = mapped_column(Date)
    corporate_action_flagged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    corporate_action_reason: Mapped[str | None] = mapped_column(String(200))


class PriceBar(Base):
    __tablename__ = "price_bars"
    __table_args__ = (
        CheckConstraint("close_cents > 0", name="close_positive"),
        CheckConstraint("adj_close_cents > 0", name="adj_close_positive"),
        CheckConstraint("volume >= 0", name="volume_non_negative"),
    )

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open_cents: Mapped[int | None] = mapped_column(BigInteger)
    high_cents: Mapped[int | None] = mapped_column(BigInteger)
    low_cents: Mapped[int | None] = mapped_column(BigInteger)
    close_cents: Mapped[int] = mapped_column(BigInteger)
    adj_close_cents: Mapped[int] = mapped_column(BigInteger)
    volume: Mapped[int] = mapped_column(BigInteger, default=0)
    source: Mapped[str] = mapped_column(String(32))
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class QuoteCache(Base):
    __tablename__ = "quote_cache"
    __table_args__ = (CheckConstraint("price_cents > 0", name="price_positive"),)

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    price_cents: Mapped[int] = mapped_column(BigInteger)
    previous_close_cents: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(8))
    market_state: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(32))
    as_of: Mapped[datetime] = mapped_column(UTCDateTime)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)
    latency: Mapped[str] = mapped_column(String(16), default="unknown")
    time_basis: Mapped[str] = mapped_column(String(32), default="unknown")


class SearchCache(Base):
    """Short-lived provider search cache shared by all workers."""

    __tablename__ = "search_cache"

    query: Mapped[str] = mapped_column(String(100), primary_key=True)
    results_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(32))
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class RateLimit(Base):
    """Failure counters for login and password-reset throttling."""

    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(400), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    window_started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
