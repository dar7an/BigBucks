"""Cached market-data reads. Quotes live in quote_cache; daily bars in price_bars."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from flask import current_app
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from ..db import get_session, require_clean_session
from ..models import Instrument, PriceBar, QuoteCache, utcnow
from ..validation import normalize_ticker, valid_ticker
from . import get_provider
from .base import MarketDataError, ProviderBar, ProviderQuote, ProviderUnavailable, SearchResult

log = logging.getLogger(__name__)
BIGINT_MAX = 9_223_372_036_854_775_807


def _cache_session() -> Session:
    """Return the request session only when no unrelated unit-of-work is pending."""
    session = get_session()
    require_clean_session(session, "market-data cache access")
    return session


class QuoteUnavailable(MarketDataError):
    """No fresh quote could be obtained; orders must not fill."""


@dataclass(frozen=True)
class Quote:
    ticker: str
    price_cents: int
    previous_close_cents: int | None
    currency: str
    market_state: str
    source: str
    as_of: datetime
    fetched_at: datetime
    stale: bool

    def as_json(self) -> dict[str, Any]:
        change = (
            self.price_cents - self.previous_close_cents
            if self.previous_close_cents is not None
            else None
        )
        return {
            "ticker": self.ticker,
            "price_cents": self.price_cents,
            "previous_close_cents": self.previous_close_cents,
            "change_cents": change,
            "change_pct": (
                round(change / self.previous_close_cents * 100, 4)
                if change is not None and self.previous_close_cents
                else None
            ),
            "currency": self.currency,
            "market_state": self.market_state,
            "source": self.source,
            "as_of": self.as_of.isoformat(),
            "fetched_at": self.fetched_at.isoformat(),
            "delayed": True,
            "stale": self.stale,
        }


UpdateMode = Literal["replace", "fill_missing", "prefer_new"]


def _upsert(
    session: Session,
    model: Any,
    rows: list[dict[str, Any]],
    keys: list[str],
    *,
    update_mode: UpdateMode = "replace",
) -> None:
    if not rows:
        return
    dialect = session.get_bind().dialect.name
    insert_fn = postgresql.insert if dialect == "postgresql" else sqlite.insert
    table = model.__table__
    for chunk_start in range(0, len(rows), 500):
        stmt = insert_fn(table).values(rows[chunk_start : chunk_start + 500])
        updates = {}
        for column in table.columns:
            if column.name in keys:
                continue
            if update_mode == "fill_missing":
                updates[column.name] = func.coalesce(column, stmt.excluded[column.name])
            elif update_mode == "prefer_new":
                updates[column.name] = func.coalesce(stmt.excluded[column.name], column)
            else:
                updates[column.name] = stmt.excluded[column.name]
        session.execute(stmt.on_conflict_do_update(index_elements=keys, set_=updates))


def _from_cache(row: QuoteCache, stale: bool) -> Quote:
    return Quote(
        ticker=row.ticker,
        price_cents=row.price_cents,
        previous_close_cents=row.previous_close_cents,
        currency=row.currency,
        market_state=row.market_state,
        source=row.source,
        as_of=row.as_of,
        fetched_at=row.fetched_at,
        stale=stale,
    )


def _valid_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_quote(pq: ProviderQuote, requested_ticker: str) -> ProviderQuote:
    if normalize_ticker(pq.ticker) != requested_ticker:
        raise ProviderUnavailable("Market data provider returned the wrong symbol.")
    prices = [
        pq.price_cents,
        *([pq.previous_close_cents] if pq.previous_close_cents is not None else []),
    ]
    if any(not _valid_int(price) or price <= 0 or price > BIGINT_MAX for price in prices):
        raise ProviderUnavailable("Market data provider returned an invalid price.")
    if not isinstance(pq.as_of, datetime) or pq.as_of.tzinfo is None:
        raise ProviderUnavailable("Market data provider returned an invalid quote timestamp.")
    if not isinstance(pq.market_state, str) or pq.market_state not in {
        "open",
        "pre",
        "post",
        "closed",
        "unknown",
    }:
        raise ProviderUnavailable("Market data provider returned an invalid market state.")
    lengths = (
        (pq.currency, 8, True),
        (pq.market_state, 16, True),
        (pq.source, 32, True),
        (pq.name, 200, False),
        (pq.exchange, 64, False),
        (pq.instrument_type, 32, False),
    )
    if any(
        not isinstance(value, str) or not value or len(value) > maximum
        for value, maximum, required in lengths
        if required or value is not None
    ):
        raise ProviderUnavailable("Market data provider returned invalid metadata.")
    return replace(pq, ticker=requested_ticker)


def _validate_bars(bars: list[ProviderBar], ticker: str, start: date) -> list[ProviderBar]:
    seen: set[date] = set()
    for bar in bars:
        if bar.date < start:
            raise ProviderUnavailable(
                f"Market data provider returned out-of-range bars for {ticker}."
            )
        if bar.date in seen:
            raise ProviderUnavailable(f"Market data provider returned duplicate bars for {ticker}.")
        seen.add(bar.date)
        if not isinstance(bar.date, date):
            raise ProviderUnavailable(f"Market data provider returned invalid bars for {ticker}.")
        optional_prices = (bar.open_cents, bar.high_cents, bar.low_cents)
        checked_prices = (
            bar.close_cents,
            bar.adj_close_cents,
            *(price for price in optional_prices if price is not None),
        )
        if (
            any(
                not _valid_int(price) or price <= 0 or price > BIGINT_MAX
                for price in checked_prices
            )
            or not _valid_int(bar.volume)
            or bar.volume < 0
            or bar.volume > BIGINT_MAX
        ):
            raise ProviderUnavailable(f"Market data provider returned invalid bars for {ticker}.")
    return bars


def _store_quote(session: Session, pq: ProviderQuote, fetched_at: datetime) -> None:
    _upsert(
        session,
        QuoteCache,
        [
            {
                "ticker": pq.ticker,
                "price_cents": pq.price_cents,
                "previous_close_cents": pq.previous_close_cents,
                "currency": pq.currency,
                "market_state": pq.market_state,
                "source": pq.source,
                "as_of": pq.as_of,
                "fetched_at": fetched_at,
            }
        ],
        ["ticker"],
    )
    if any((pq.name, pq.exchange, pq.instrument_type, pq.currency)):
        _upsert(
            session,
            Instrument,
            [
                {
                    "ticker": pq.ticker,
                    "name": pq.name,
                    "exchange": pq.exchange,
                    "instrument_type": pq.instrument_type,
                    "currency": pq.currency,
                    "source": pq.source,
                    "updated_at": fetched_at,
                }
            ],
            ["ticker"],
            update_mode="fill_missing",
        )


def get_quote(ticker: str, *, require_fresh: bool = False) -> Quote:
    """Return a delayed quote.

    Fresh means fetched from the provider within QUOTE_TTL_SECONDS. With
    ``require_fresh`` a provider failure raises QuoteUnavailable instead of
    serving the cache, so orders never fill at silently stale prices. Cache
    commits are refused if the request session already contains unrelated
    uncommitted work.
    """
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        raise MarketDataError("Enter a valid ticker symbol.")
    session = _cache_session()
    ttl = timedelta(seconds=int(current_app.config["QUOTE_TTL_SECONDS"]))
    now = utcnow()
    cached_row = session.get(QuoteCache, ticker)
    cached = _from_cache(cached_row, stale=False) if cached_row is not None else None
    if cached is not None and now - cached.fetched_at <= ttl:
        return cached
    # The cache lookup is complete. Do not hold a database transaction/lock open
    # across a network call; the clean-session guard above makes rollback safe.
    session.rollback()
    try:
        pq = _validate_quote(get_provider().quote(ticker), ticker)
    except ProviderUnavailable as exc:
        log.warning("quote fetch failed for %s: %s", ticker, exc)
        if require_fresh:
            raise QuoteUnavailable(
                f"A current price for {ticker} is unavailable right now, so the order was not "
                "placed. Try again in a minute."
            ) from exc
        if cached is not None:
            return replace(cached, stale=True)
        raise
    _store_quote(session, pq, now)
    session.commit()
    return Quote(
        ticker=ticker,
        price_cents=pq.price_cents,
        previous_close_cents=pq.previous_close_cents,
        currency=pq.currency,
        market_state=pq.market_state,
        source=pq.source,
        as_of=pq.as_of,
        fetched_at=now,
        stale=False,
    )


@dataclass(frozen=True)
class BarSeries:
    ticker: str
    bars: list[PriceBar]
    stale: bool
    source: str | None


def _bars_query(session: Session, ticker: str, start: date) -> list[PriceBar]:
    return list(
        session.scalars(
            select(PriceBar)
            .where(PriceBar.ticker == ticker, PriceBar.date >= start)
            .order_by(PriceBar.date)
        )
    )


def _store_bars(session: Session, ticker: str, bars: list[ProviderBar], source: str) -> None:
    now = utcnow()
    _upsert(
        session,
        PriceBar,
        [
            {
                "ticker": ticker,
                "date": b.date,
                "open_cents": b.open_cents,
                "high_cents": b.high_cents,
                "low_cents": b.low_cents,
                "close_cents": b.close_cents,
                "adj_close_cents": b.adj_close_cents,
                "volume": b.volume,
                "source": source,
                "fetched_at": now,
            }
            for b in bars
        ],
        ["ticker", "date"],
    )


def _store_bar_metadata(session: Session, ticker: str, source: str, refreshed_at: datetime) -> None:
    _upsert(
        session,
        Instrument,
        [
            {
                "ticker": ticker,
                "source": source,
                "updated_at": refreshed_at,
                "bars_refreshed_at": refreshed_at,
                "bars_source": source,
            }
        ],
        ["ticker"],
        update_mode="prefer_new",
    )


def get_bars(ticker: str, start: date) -> BarSeries:
    """Daily bars from ``start``, refreshing from the provider when the cache is old."""
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        raise MarketDataError("Enter a valid ticker symbol.")
    session = _cache_session()
    instrument = session.get(Instrument, ticker)
    first = session.scalar(
        select(PriceBar.date).where(PriceBar.ticker == ticker).order_by(PriceBar.date).limit(1)
    )
    last = session.scalar(
        select(PriceBar.date)
        .where(PriceBar.ticker == ticker)
        .order_by(PriceBar.date.desc())
        .limit(1)
    )
    refreshed = instrument.bars_refreshed_at if instrument else None
    source = instrument.bars_source if instrument else None
    ttl = timedelta(seconds=int(current_app.config["BARS_TTL_SECONDS"]))
    needs_backfill = first is None or first > start + timedelta(days=5)
    needs_refresh = refreshed is None or utcnow() - refreshed > ttl
    stale = False
    if needs_backfill or needs_refresh:
        fetch_from = start if needs_backfill or last is None else last - timedelta(days=7)
        provider = get_provider()
        # Keep provider I/O outside the database transaction.
        session.rollback()
        try:
            fetched = _validate_bars(provider.daily_bars(ticker, fetch_from), ticker, fetch_from)
        except ProviderUnavailable as exc:
            log.warning("bar fetch failed for %s: %s", ticker, exc)
            if first is None:
                raise
            stale = True
        else:
            refreshed_at = utcnow()
            _store_bars(session, ticker, fetched, provider.name)
            _store_bar_metadata(session, ticker, provider.name, refreshed_at)
            session.commit()
            if instrument is not None:
                session.expire(instrument)
            source = provider.name
    bars = _bars_query(session, ticker, start)
    return BarSeries(ticker, bars, stale, source)


def _clip(value: object, maximum: int) -> str | None:
    return value[:maximum] if isinstance(value, str) else None


def search(query: str) -> list[SearchResult]:
    session = _cache_session()
    # Search has no cache lookup, so end the clean request transaction before I/O.
    session.rollback()
    provider = get_provider()
    results = provider.search(query)
    seen: set[str] = set()
    unique = []
    rows = []
    now = utcnow()
    for item in results:
        symbol = normalize_ticker(item.symbol)
        if symbol in seen or not valid_ticker(symbol):
            continue
        seen.add(symbol)
        item = SearchResult(
            symbol=symbol,
            name=_clip(item.name, 200),
            exchange=_clip(item.exchange, 64),
            instrument_type=_clip(item.instrument_type, 32),
            currency=_clip(item.currency, 8),
            sector=_clip(item.sector, 100),
            industry=_clip(item.industry, 100),
        )
        unique.append(item)
        rows.append(
            {
                "ticker": symbol,
                "name": _clip(item.name, 200),
                "exchange": _clip(item.exchange, 64),
                "instrument_type": _clip(item.instrument_type, 32),
                "currency": _clip(item.currency, 8),
                "sector": _clip(item.sector, 100),
                "industry": _clip(item.industry, 100),
                "source": provider.name[:32],
                "updated_at": now,
            }
        )
    _upsert(session, Instrument, rows, ["ticker"], update_mode="prefer_new")
    session.commit()
    return unique


def instrument_json(ticker: str) -> dict[str, Any]:
    instrument = get_session().get(Instrument, ticker)
    if instrument is None:
        return {
            "ticker": ticker,
            "name": None,
            "exchange": None,
            "type": None,
            "currency": None,
            "sector": None,
            "industry": None,
        }
    return {
        "ticker": instrument.ticker,
        "name": instrument.name,
        "exchange": instrument.exchange,
        "type": instrument.instrument_type,
        "currency": instrument.currency,
        "sector": instrument.sector,
        "industry": instrument.industry,
    }


def today_utc() -> date:
    return datetime.now(UTC).date()
