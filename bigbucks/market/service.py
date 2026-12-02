"""Cached market-data reads. Quotes live in quote_cache; daily bars in price_bars."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from flask import current_app
from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Instrument, PriceBar, QuoteCache, utcnow
from ..validation import normalize_ticker, valid_ticker
from . import get_provider
from .base import MarketDataError, ProviderBar, ProviderQuote, ProviderUnavailable, SearchResult

log = logging.getLogger(__name__)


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


def _upsert(session: Session, model: Any, rows: list[dict[str, Any]], keys: list[str]) -> None:
    if not rows:
        return
    dialect = session.get_bind().dialect.name
    insert_fn = postgresql.insert if dialect == "postgresql" else sqlite.insert
    table = model.__table__
    for chunk_start in range(0, len(rows), 500):
        stmt = insert_fn(table).values(rows[chunk_start : chunk_start + 500])
        updates = {c.name: stmt.excluded[c.name] for c in table.columns if c.name not in keys}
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
    if pq.name or pq.exchange:
        existing = session.get(Instrument, pq.ticker)
        if existing is None:
            session.add(
                Instrument(
                    ticker=pq.ticker,
                    name=pq.name,
                    exchange=pq.exchange,
                    instrument_type=pq.instrument_type,
                    currency=pq.currency,
                    source=pq.source,
                )
            )
        else:
            existing.name = existing.name or pq.name
            existing.exchange = existing.exchange or pq.exchange
            existing.instrument_type = existing.instrument_type or pq.instrument_type
            existing.currency = existing.currency or pq.currency


def get_quote(ticker: str, *, require_fresh: bool = False) -> Quote:
    """Return a delayed quote.

    Fresh means fetched from the provider within QUOTE_TTL_SECONDS. With
    ``require_fresh`` a provider failure raises QuoteUnavailable instead of
    serving the cache, so orders never fill at silently stale prices.
    """
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        raise MarketDataError("Enter a valid ticker symbol.")
    session = get_session()
    ttl = timedelta(seconds=int(current_app.config["QUOTE_TTL_SECONDS"]))
    now = utcnow()
    cached = session.get(QuoteCache, ticker)
    if cached is not None and now - cached.fetched_at <= ttl:
        return _from_cache(cached, stale=False)
    try:
        pq = get_provider().quote(ticker)
    except ProviderUnavailable as exc:
        log.warning("quote fetch failed for %s: %s", ticker, exc)
        if require_fresh:
            raise QuoteUnavailable(
                f"A current price for {ticker} is unavailable right now, so the order was not "
                "placed. Try again in a minute."
            ) from exc
        if cached is not None:
            return _from_cache(cached, stale=True)
        raise
    _store_quote(session, pq, now)
    session.commit()
    if cached is not None:
        session.expire(cached)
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


def get_bars(ticker: str, start: date) -> BarSeries:
    """Daily bars from ``start``, refreshing from the provider when the cache is old."""
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        raise MarketDataError("Enter a valid ticker symbol.")
    session = get_session()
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
    ttl = timedelta(seconds=int(current_app.config["BARS_TTL_SECONDS"]))
    refreshed = instrument.bars_refreshed_at if instrument else None
    needs_backfill = first is None or first > start + timedelta(days=5)
    needs_refresh = refreshed is None or utcnow() - refreshed > ttl
    stale = False
    if needs_backfill or needs_refresh:
        fetch_from = start if needs_backfill or last is None else last - timedelta(days=7)
        provider = get_provider()
        try:
            fetched = provider.daily_bars(ticker, fetch_from)
        except ProviderUnavailable as exc:
            log.warning("bar fetch failed for %s: %s", ticker, exc)
            if first is None:
                raise
            stale = True
        else:
            _store_bars(session, ticker, fetched, provider.name)
            if instrument is None:
                instrument = Instrument(ticker=ticker, source=provider.name)
                session.add(instrument)
            instrument.bars_refreshed_at = utcnow()
            instrument.bars_source = provider.name
            session.commit()
            session.expire_all()
    bars = _bars_query(session, ticker, start)
    return BarSeries(ticker, bars, stale, instrument.bars_source if instrument else None)


def search(query: str) -> list[SearchResult]:
    results = get_provider().search(query)
    session = get_session()
    seen: set[str] = set()
    unique = []
    for item in results:
        if item.symbol in seen or not valid_ticker(item.symbol):
            continue
        seen.add(item.symbol)
        unique.append(item)
        instrument = session.get(Instrument, item.symbol)
        if instrument is None:
            session.add(
                Instrument(
                    ticker=item.symbol,
                    name=item.name,
                    exchange=item.exchange,
                    instrument_type=item.instrument_type,
                    currency=item.currency,
                    sector=item.sector,
                    industry=item.industry,
                    source=get_provider().name,
                )
            )
        else:
            for attr, value in (
                ("name", item.name),
                ("exchange", item.exchange),
                ("instrument_type", item.instrument_type),
                ("currency", item.currency),
                ("sector", item.sector),
                ("industry", item.industry),
            ):
                if value:
                    setattr(instrument, attr, value)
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
