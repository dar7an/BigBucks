"""Alpha Vantage adapter (https://www.alphavantage.co/documentation/).

Development-only in BigBucks. GLOBAL_QUOTE does not prove currency, instrument type,
or an exact intraday timestamp, so this adapter is not production-eligible and its
quotes are represented only as end-of-day/session-close data.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import requests

from ..money import decimal_to_cents
from .base import (
    HttpProvider,
    ProviderBar,
    ProviderQuote,
    ProviderUnavailable,
    SearchResult,
    UnknownSymbol,
    guard_provider_response,
)

BASE_URL = "https://www.alphavantage.co/query"
NEW_YORK = ZoneInfo("America/New_York")


def _cents(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        cents = decimal_to_cents(value)
    except ValueError:
        return None
    return cents if cents > 0 else None


class AlphaVantageProvider(HttpProvider):
    name = "alphavantage"
    production_eligible = False

    def __init__(self, api_key: str, timeout: float = 6.0, session: requests.Session | None = None):
        super().__init__(timeout, session)
        if not api_key:
            raise ValueError("ALPHA_VANTAGE_API_KEY is required")
        self.api_key = api_key

    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        payload = self.get_json(BASE_URL, params={**params, "apikey": self.api_key})
        if not isinstance(payload, dict):
            raise ProviderUnavailable("Market data provider returned an invalid response.")
        if payload.get("Note") or payload.get("Information"):
            raise ProviderUnavailable("Market data provider rate limit reached. Try again shortly.")
        if payload.get("Error Message"):
            raise UnknownSymbol("That symbol was not found.")
        return payload

    @guard_provider_response
    def quote(self, ticker: str) -> ProviderQuote:
        data = self._get({"function": "GLOBAL_QUOTE", "symbol": ticker}).get("Global Quote") or {}
        if not data:
            raise UnknownSymbol(f"{ticker} was not found.")
        price = _cents(data.get("05. price"))
        try:
            day = date.fromisoformat(str(data.get("07. latest trading day")))
        except ValueError:
            day = None
        if price is None or day is None:
            raise ProviderUnavailable(f"No current price for {ticker}.")
        as_of = datetime.combine(day, time(16, 0), NEW_YORK)
        return ProviderQuote(
            ticker=str(data.get("01. symbol") or ticker).upper(),
            price_cents=price,
            previous_close_cents=_cents(data.get("08. previous close")),
            currency=None,
            market_state="unknown",
            as_of=as_of,
            source=self.name,
            latency="end_of_day",
            time_basis="session_close",
        )

    @guard_provider_response
    def daily_bars(self, ticker: str, start: date) -> list[ProviderBar]:
        compact = start >= datetime.now(UTC).date() - timedelta(days=130)
        data = self._get(
            {
                "function": "TIME_SERIES_DAILY",
                "symbol": ticker,
                "outputsize": "compact" if compact else "full",
            }
        )
        series = data.get("Time Series (Daily)")
        if not isinstance(series, dict):
            raise ProviderUnavailable("Unexpected market-data response.")
        bars = []
        for raw_day, values in series.items():
            try:
                day = date.fromisoformat(raw_day)
            except ValueError:
                continue
            close = _cents((values or {}).get("4. close"))
            if close is None or day < start:
                continue
            bars.append(
                ProviderBar(
                    date=day,
                    open_cents=_cents(values.get("1. open")),
                    high_cents=_cents(values.get("2. high")),
                    low_cents=_cents(values.get("3. low")),
                    close_cents=close,
                    adj_close_cents=close,
                    volume=max(0, int(float(values.get("5. volume") or 0))),
                )
            )
        bars.sort(key=lambda b: b.date)
        return bars

    @guard_provider_response
    def search(self, query: str) -> list[SearchResult]:
        data = self._get({"function": "SYMBOL_SEARCH", "keywords": query})
        return [
            SearchResult(
                symbol=str(item.get("1. symbol") or "").upper(),
                name=item.get("2. name"),
                exchange=item.get("4. region"),
                instrument_type=item.get("3. type"),
                currency=item.get("8. currency"),
            )
            for item in data.get("bestMatches") or []
            if item.get("1. symbol")
        ]
