"""Twelve Data adapter (https://twelvedata.com/docs).

Display and redistribution rights depend on the operator's Twelve Data plan/agreement.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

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

BASE_URL = "https://api.twelvedata.com"


def _cents(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        cents = decimal_to_cents(value)
    except ValueError:
        return None
    return cents if cents > 0 else None


class TwelveDataProvider(HttpProvider):
    name = "twelvedata"
    production_eligible = True

    def __init__(self, api_key: str, timeout: float = 4.0, session: requests.Session | None = None):
        if not api_key:
            raise ValueError("TWELVE_DATA_API_KEY is required")
        super().__init__(timeout, session, headers={"Authorization": f"apikey {api_key}"})

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = self.get_json(f"{BASE_URL}{path}", params=params)
        if not isinstance(payload, dict):
            raise ProviderUnavailable("Market data provider returned an invalid response.")
        if payload.get("status") == "error":
            code = int(payload.get("code") or 0)
            if code in {400, 404}:
                raise UnknownSymbol("That symbol was not found.")
            raise ProviderUnavailable("Market data is temporarily unavailable.")
        return payload

    @guard_provider_response
    def quote(self, ticker: str) -> ProviderQuote:
        data = self._get("/quote", {"symbol": ticker, "interval": "1day"})
        price = _cents(data.get("close"))
        stamp = data.get("last_quote_at") or data.get("timestamp")
        if price is None or not isinstance(stamp, int | float):
            raise ProviderUnavailable(f"No current price for {ticker}.")
        is_open = data.get("is_market_open")
        return ProviderQuote(
            ticker=str(data.get("symbol") or ticker).upper(),
            price_cents=price,
            previous_close_cents=_cents(data.get("previous_close")),
            currency=str(data.get("currency")) if data.get("currency") else None,
            market_state="open" if is_open is True else "closed" if is_open is False else "unknown",
            as_of=datetime.fromtimestamp(stamp, UTC),
            source=self.name,
            latency="unknown",
            time_basis="provider_timestamp",
            name=data.get("name"),
            exchange=data.get("exchange"),
            instrument_type=data.get("type"),
        )

    @guard_provider_response
    def daily_bars(self, ticker: str, start: date) -> list[ProviderBar]:
        data = self._get(
            "/time_series",
            {
                "symbol": ticker,
                "interval": "1day",
                "start_date": start.isoformat(),
                "order": "ASC",
                "outputsize": 5000,
                "adjust": "none",
            },
        )
        bars = []
        for row in data.get("values") or []:
            close = _cents(row.get("close"))
            try:
                day = date.fromisoformat(str(row.get("datetime"))[:10])
            except ValueError:
                continue
            if close is None or day < start:
                continue
            bars.append(
                ProviderBar(
                    date=day,
                    open_cents=_cents(row.get("open")),
                    high_cents=_cents(row.get("high")),
                    low_cents=_cents(row.get("low")),
                    close_cents=close,
                    adj_close_cents=close,
                    volume=max(0, int(float(row.get("volume") or 0))),
                )
            )
        bars.sort(key=lambda b: b.date)
        return bars

    @guard_provider_response
    def search(self, query: str) -> list[SearchResult]:
        data = self._get("/symbol_search", {"symbol": query, "outputsize": 10})
        return [
            SearchResult(
                symbol=str(item.get("symbol") or "").upper(),
                name=item.get("instrument_name"),
                exchange=item.get("exchange"),
                instrument_type=item.get("instrument_type"),
                currency=item.get("currency"),
            )
            for item in data.get("data") or []
            if item.get("symbol")
        ]
