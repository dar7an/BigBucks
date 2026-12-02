"""Yahoo Finance chart/search adapter — explicit-permission development use only.

Yahoo prohibits automated access or collection for any purpose without express prior
permission. Local/non-commercial use is not an exemption. The app refuses to start in
production with this adapter and requires YAHOO_DEV_ACKNOWLEDGE_TERMS=1 elsewhere.
"""

from __future__ import annotations

import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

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

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
SEARCH_URL = "https://query1.finance.yahoo.com/v1/finance/search"
TRADABLE_TYPES = {"EQUITY", "ETF", "MUTUALFUND"}


def _cents(value: Any) -> int | None:
    if value is None:
        return None
    try:
        cents = decimal_to_cents(value)
    except ValueError:
        return None
    return cents if cents > 0 else None


def _market_state(meta: dict[str, Any], now: float) -> str:
    periods = meta.get("currentTradingPeriod") or {}
    for key, label in (("regular", "open"), ("pre", "pre"), ("post", "post")):
        period = periods.get(key) or {}
        start, end = period.get("start"), period.get("end")
        if isinstance(start, int | float) and isinstance(end, int | float) and start <= now < end:
            return label
    return "closed" if periods else "unknown"


class YahooDevProvider(HttpProvider):
    name = "yahoo_dev"
    production_eligible = False

    def _chart(self, ticker: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = self.get_json(CHART_URL.format(ticker=ticker), params=params)
        chart = (payload or {}).get("chart") or {}
        error = chart.get("error")
        results = chart.get("result") or []
        if error:
            code = error.get("code", "")
            if code == "Not Found":
                raise UnknownSymbol(f"{ticker} was not found.")
            raise ProviderUnavailable("Market data is temporarily unavailable.")
        if not results:
            raise UnknownSymbol(f"{ticker} was not found.")
        return results[0]

    @guard_provider_response
    def quote(self, ticker: str) -> ProviderQuote:
        result = self._chart(ticker, {"range": "1d", "interval": "1d"})
        meta = result.get("meta") or {}
        price = _cents(meta.get("regularMarketPrice"))
        market_time = meta.get("regularMarketTime")
        if price is None or not isinstance(market_time, int | float):
            raise ProviderUnavailable(f"No current price for {ticker}.")
        return ProviderQuote(
            ticker=str(meta.get("symbol") or ticker).upper(),
            price_cents=price,
            previous_close_cents=_cents(
                meta.get("chartPreviousClose") or meta.get("previousClose")
            ),
            currency=str(meta.get("currency")) if meta.get("currency") else None,
            market_state=_market_state(meta, time.time()),
            as_of=datetime.fromtimestamp(market_time, UTC),
            source=self.name,
            latency="unknown",
            time_basis="provider_timestamp",
            name=meta.get("longName") or meta.get("shortName"),
            exchange=meta.get("fullExchangeName") or meta.get("exchangeName"),
            instrument_type=meta.get("instrumentType"),
        )

    @guard_provider_response
    def daily_bars(self, ticker: str, start: date) -> list[ProviderBar]:
        period1 = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp())
        period2 = int((datetime.now(UTC) + timedelta(days=1)).timestamp())
        result = self._chart(
            ticker,
            {
                "period1": period1,
                "period2": period2,
                "interval": "1d",
                "events": "div,split",
                "includeAdjustedClose": "true",
            },
        )
        meta = result.get("meta") or {}
        offset = int(meta.get("gmtoffset") or 0)
        stamps = result.get("timestamp") or []
        indicators = result.get("indicators") or {}
        quote = (indicators.get("quote") or [{}])[0]
        bars: dict[date, ProviderBar] = {}
        for i, stamp in enumerate(stamps):
            close = _cents(_at(quote.get("close"), i))
            if close is None:
                continue
            day = datetime.fromtimestamp(stamp + offset, UTC).date()
            if day < start:
                continue
            bars[day] = ProviderBar(
                date=day,
                open_cents=_cents(_at(quote.get("open"), i)),
                high_cents=_cents(_at(quote.get("high"), i)),
                low_cents=_cents(_at(quote.get("low"), i)),
                close_cents=close,
                # Positions do not receive corporate-action adjustments, so compare raw closes.
                adj_close_cents=close,
                volume=max(0, int(_at(quote.get("volume"), i) or 0)),
            )
        return [bars[d] for d in sorted(bars)]

    @guard_provider_response
    def search(self, query: str) -> list[SearchResult]:
        payload = self.get_json(
            SEARCH_URL,
            params={"q": query, "quotesCount": 10, "newsCount": 0, "listsCount": 0},
        )
        results = []
        for item in (payload or {}).get("quotes") or []:
            symbol = str(item.get("symbol") or "").upper()
            if not symbol or item.get("quoteType") not in TRADABLE_TYPES:
                continue
            results.append(
                SearchResult(
                    symbol=symbol,
                    name=item.get("longname") or item.get("shortname"),
                    exchange=item.get("exchDisp") or item.get("exchange"),
                    instrument_type=item.get("typeDisp") or item.get("quoteType"),
                    sector=item.get("sectorDisp") or item.get("sector"),
                    industry=item.get("industryDisp") or item.get("industry"),
                )
            )
        return results


def _at(values: Any, index: int) -> Any:
    if not isinstance(values, list) or index >= len(values):
        return None
    return values[index]
