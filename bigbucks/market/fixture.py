"""Deterministic synthetic prices for offline development. Refused in production.

Every quote is labelled source="fixture" so the UI can never pass it off as real data.
"""

from __future__ import annotations

import hashlib
import random
from datetime import UTC, date, datetime, timedelta

from ..validation import valid_ticker
from .base import MarketDataProvider, ProviderBar, ProviderQuote, SearchResult, UnknownSymbol


def _walk(ticker: str, start: date, end: date) -> list[ProviderBar]:
    seed = int.from_bytes(hashlib.sha256(ticker.encode()).digest()[:8], "big")
    rng = random.Random(seed)
    anchor = date(2020, 1, 1)
    price = 2_000 + seed % 40_000
    bars = []
    day = anchor
    while day <= end:
        if day.weekday() < 5:
            step = rng.randint(-150, 160)
            price = max(100, price + price * step // 10_000)
            if day >= start:
                bars.append(ProviderBar(day, price, price, price, price, price, 1_000_000))
        day += timedelta(days=1)
    return bars


class FixtureProvider(MarketDataProvider):
    name = "fixture"
    production_eligible = False

    def _check(self, ticker: str) -> None:
        if not valid_ticker(ticker):
            raise UnknownSymbol(f"{ticker} was not found.")

    def quote(self, ticker: str) -> ProviderQuote:
        self._check(ticker)
        today = datetime.now(UTC).date()
        bars = _walk(ticker, today - timedelta(days=10), today)
        last, prev = bars[-1], bars[-2]
        return ProviderQuote(
            ticker=ticker,
            price_cents=last.close_cents,
            previous_close_cents=prev.close_cents,
            currency="USD",
            market_state="closed",
            as_of=datetime(last.date.year, last.date.month, last.date.day, 21, tzinfo=UTC),
            source=self.name,
            latency="synthetic",
            time_basis="synthetic",
            name=f"{ticker} (synthetic)",
            exchange="FIXTURE",
            instrument_type="EQUITY",
        )

    def daily_bars(self, ticker: str, start: date) -> list[ProviderBar]:
        self._check(ticker)
        return _walk(ticker, start, datetime.now(UTC).date())

    def search(self, query: str) -> list[SearchResult]:
        ticker = query.strip().upper()
        if not valid_ticker(ticker):
            return []
        return [SearchResult(ticker, f"{ticker} (synthetic)", "FIXTURE", "EQUITY", "USD")]
