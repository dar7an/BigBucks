"""Cached market-data reads. Quotes live in quote_cache; daily bars in price_bars."""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from typing import Any, Literal

from flask import current_app
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from ..db import get_session, require_clean_session
from ..models import Instrument, PriceBar, QuoteCache, SearchCache, utcnow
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


class UnsupportedInstrument(MarketDataError):
    """The instrument is outside BigBucks's USD equity/ETF trading universe."""


QUOTE_LATENCIES = {"real_time", "delayed", "end_of_day", "synthetic", "unknown"}
QUOTE_TIME_BASES = {"provider_timestamp", "session_close", "synthetic", "unknown"}
TRADABLE_INSTRUMENT_TYPES = {"equity", "common stock", "etf", "exchange traded fund"}
UNSUPPORTED_INSTRUMENT_MESSAGE = (
    "BigBucks supports only USD-listed equities and ETFs; this instrument cannot be traded."
)


def _canonical_instrument_type(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    canonical = " ".join(value.strip().lower().replace("-", " ").split())
    return canonical if canonical in TRADABLE_INSTRUMENT_TYPES else None


def _tradable_metadata(currency: object, instrument_type: object) -> bool:
    return (
        isinstance(currency, str)
        and currency.strip().upper() == "USD"
        and _canonical_instrument_type(instrument_type) is not None
    )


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
    latency: str = "unknown"
    time_basis: str = "unknown"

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
            "latency": self.latency,
            "time_basis": self.time_basis,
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
        latency=row.latency,
        time_basis=row.time_basis,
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
    if pq.latency not in QUOTE_LATENCIES or pq.time_basis not in QUOTE_TIME_BASES:
        raise ProviderUnavailable("Market data provider returned invalid quote semantics.")
    lengths = (
        (pq.currency, 8, False),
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
    currency = pq.currency.strip().upper() if isinstance(pq.currency, str) else None
    return replace(pq, ticker=requested_ticker, currency=currency)


def _validate_tradable_quote(pq: ProviderQuote) -> None:
    if not _tradable_metadata(pq.currency, pq.instrument_type):
        raise UnsupportedInstrument(UNSUPPORTED_INSTRUMENT_MESSAGE)


def _instrument_metadata(session: Session, ticker: str) -> dict[str, str | None]:
    instrument = session.get(Instrument, ticker)
    if instrument is None:
        return {"currency": None, "instrument_type": None, "name": None, "exchange": None}
    return {
        "currency": instrument.currency,
        "instrument_type": instrument.instrument_type,
        "name": instrument.name,
        "exchange": instrument.exchange,
    }


def _enrich_quote_metadata(session: Session, pq: ProviderQuote) -> ProviderQuote:
    """Fill missing provider quote metadata from the validated instrument cache.

    Alpha Vantage quotes do not carry currency/type. One exact symbol-search result
    can establish them once; after that the instruments table avoids another vendor
    fanout on every quote refresh. Missing or contradictory proof remains untradable.
    """
    if pq.currency and pq.instrument_type:
        return pq
    metadata = _instrument_metadata(session, pq.ticker)
    if not metadata["currency"] or not metadata["instrument_type"]:
        session.rollback()
        with contextlib.suppress(MarketDataError):
            search(pq.ticker)
        metadata = _instrument_metadata(session, pq.ticker)
    return replace(
        pq,
        currency=pq.currency or metadata["currency"],
        instrument_type=pq.instrument_type or metadata["instrument_type"],
        name=pq.name or metadata["name"],
        exchange=pq.exchange or metadata["exchange"],
    )


def _validate_bars(bars: list[ProviderBar], ticker: str, start: date) -> list[ProviderBar]:
    seen: set[date] = set()
    for bar in bars:
        if not isinstance(bar.date, date):
            raise ProviderUnavailable(f"Market data provider returned invalid bars for {ticker}.")
        if bar.date < start:
            raise ProviderUnavailable(
                f"Market data provider returned out-of-range bars for {ticker}."
            )
        if bar.date in seen:
            raise ProviderUnavailable(f"Market data provider returned duplicate bars for {ticker}.")
        seen.add(bar.date)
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
                "latency": pq.latency,
                "time_basis": pq.time_basis,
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


def _quote_age_problem(quote: Quote) -> str | None:
    now = utcnow()
    if quote.as_of > now + timedelta(minutes=5):
        return "the provider timestamp is in the future"
    age = now - quote.as_of
    session_close = (
        quote.market_state == "closed"
        or quote.latency == "end_of_day"
        or quote.time_basis in {"session_close", "synthetic"}
    )
    setting = (
        "ORDER_QUOTE_MAX_CLOSED_AGE_SECONDS"
        if session_close
        else "ORDER_QUOTE_MAX_OPEN_AGE_SECONDS"
    )
    if age > timedelta(seconds=int(current_app.config[setting])):
        market_label = "latest closed-session" if session_close else "current-market"
        return f"the {market_label} quote is too old for order entry"
    return None


def _ensure_order_quote_age(quote: Quote) -> None:
    problem = _quote_age_problem(quote)
    if problem:
        raise QuoteUnavailable(
            f"A usable current price for {quote.ticker} is unavailable because {problem}, "
            "so the order was not placed. Review the quote again shortly."
        )


def get_quote(ticker: str, *, require_fresh: bool = False) -> Quote:
    """Return a validated reference quote.

    Fresh means fetched from the provider within QUOTE_TTL_SECONDS. With
    ``require_fresh`` a provider failure or excessive venue-time age raises
    QuoteUnavailable instead of serving cache data, so orders never fill at
    silently stale prices.
    """
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        raise MarketDataError("Enter a valid ticker symbol.")
    session = _cache_session()
    ttl = timedelta(seconds=int(current_app.config["QUOTE_TTL_SECONDS"]))
    now = utcnow()
    cached_row = session.get(QuoteCache, ticker)
    cached = _from_cache(cached_row, stale=False) if cached_row is not None else None
    if (
        cached is not None
        and now - cached.fetched_at <= ttl
        and (not require_fresh or _quote_age_problem(cached) is None)
    ):
        return cached
    # The cache lookup is complete. Do not hold a database transaction/lock open
    # across a network call; the clean-session guard above makes rollback safe.
    session.rollback()
    try:
        pq = _validate_quote(get_provider().quote(ticker), ticker)
        pq = _enrich_quote_metadata(session, pq)
        _validate_tradable_quote(pq)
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
    quote = Quote(
        ticker=ticker,
        price_cents=pq.price_cents,
        previous_close_cents=pq.previous_close_cents,
        currency=pq.currency or "USD",
        market_state=pq.market_state,
        source=pq.source,
        as_of=pq.as_of,
        fetched_at=now,
        stale=False,
        latency=pq.latency,
        time_basis=pq.time_basis,
    )
    if require_fresh:
        _ensure_order_quote_age(quote)
    return quote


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


_SPLIT_RATIO_CANDIDATES = tuple(
    Fraction(n, d)
    for n, d in (
        (2, 1),
        (3, 1),
        (4, 1),
        (5, 1),
        (7, 1),
        (10, 1),
        (20, 1),
        (3, 2),
        (5, 2),
        (5, 4),
        (1, 2),
        (1, 3),
        (1, 4),
        (1, 5),
        (1, 7),
        (1, 10),
        (1, 20),
        (2, 3),
        (2, 5),
        (4, 5),
    )
)


def _split_like_event(bars: list[ProviderBar]) -> tuple[date, str] | None:
    """Conservative raw-price discontinuity detector; not a complete corporate-action feed."""
    ordered = sorted(bars, key=lambda bar: bar.date)
    for previous, current in zip(ordered, ordered[1:], strict=False):
        if previous.close_cents < 500 or current.close_cents < 500:
            continue
        ratio = Fraction(previous.close_cents, current.close_cents)
        for candidate in _SPLIT_RATIO_CANDIDATES:
            if abs(ratio - candidate) <= candidate / 100:
                direction = "split" if candidate > 1 else "reverse-split"
                return current.date, f"possible {direction}-like price discontinuity ({candidate})"
    return None


def _store_corporate_action_flag(
    session: Session, ticker: str, event: tuple[date, str] | None
) -> None:
    if event is None:
        return
    event_date, reason = event
    _upsert(
        session,
        Instrument,
        [
            {
                "ticker": ticker,
                "corporate_action_event_date": event_date,
                "corporate_action_flagged_at": utcnow(),
                "corporate_action_reason": reason[:200],
            }
        ],
        ["ticker"],
        update_mode="prefer_new",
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
            _store_corporate_action_flag(session, ticker, _split_like_event(fetched))
            _store_bar_metadata(session, ticker, provider.name, refreshed_at)
            session.commit()
            if instrument is not None:
                session.expire(instrument)
            source = provider.name
    bars = _bars_query(session, ticker, start)
    return BarSeries(ticker, bars, stale, source)


def _clip(value: object, maximum: int) -> str | None:
    return value[:maximum] if isinstance(value, str) else None


def _cached_search_results(row: SearchCache) -> list[SearchResult]:
    results = []
    if not isinstance(row.results_json, list):
        return results
    for item in row.results_json:
        if not isinstance(item, dict) or not isinstance(item.get("symbol"), str):
            continue
        results.append(
            SearchResult(
                symbol=item["symbol"],
                name=item.get("name"),
                exchange=item.get("exchange"),
                instrument_type=item.get("type"),
                currency=item.get("currency"),
                sector=item.get("sector"),
                industry=item.get("industry"),
            )
        )
    return results


def _normalize_search_item(item: SearchResult) -> SearchResult | None:
    symbol = normalize_ticker(item.symbol)
    currency = _clip(item.currency, 8)
    instrument_type = _clip(item.instrument_type, 32)
    if not valid_ticker(symbol) or not _tradable_metadata(currency, instrument_type):
        return None
    return SearchResult(
        symbol=symbol,
        name=_clip(item.name, 200),
        exchange=_clip(item.exchange, 64),
        instrument_type=instrument_type,
        currency=currency.strip().upper() if currency else None,
        sector=_clip(item.sector, 100),
        industry=_clip(item.industry, 100),
    )


def search(query: str) -> list[SearchResult]:
    """Provider search with a short persistent TTL shared across workers."""
    key = " ".join(query.strip().split())
    session = _cache_session()
    now = utcnow()
    ttl = timedelta(seconds=int(current_app.config["SEARCH_TTL_SECONDS"]))
    cached_row = session.get(SearchCache, key)
    if cached_row is not None and now - cached_row.fetched_at <= ttl:
        return _cached_search_results(cached_row)
    # End the cache-read transaction before provider I/O.
    session.rollback()
    provider = get_provider()
    try:
        raw_results = provider.search(key)
    except ProviderUnavailable:
        if cached_row is not None:
            return _cached_search_results(cached_row)
        raise
    seen: set[str] = set()
    unique = []
    rows = []
    stored = []
    for raw in raw_results:
        item = _normalize_search_item(raw)
        if item is None or item.symbol in seen:
            continue
        seen.add(item.symbol)
        unique.append(item)
        stored.append(item.as_json())
        rows.append(
            {
                "ticker": item.symbol,
                "name": item.name,
                "exchange": item.exchange,
                "instrument_type": item.instrument_type,
                "currency": item.currency,
                "sector": item.sector,
                "industry": item.industry,
                "source": provider.name[:32],
                "updated_at": now,
            }
        )
    _upsert(session, Instrument, rows, ["ticker"], update_mode="prefer_new")
    _upsert(
        session,
        SearchCache,
        [
            {
                "query": key,
                "results_json": stored,
                "source": provider.name[:32],
                "fetched_at": now,
            }
        ],
        ["query"],
    )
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
