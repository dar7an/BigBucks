"""Adapter parsing tests against recorded payload shapes; no network."""

from datetime import date

import pytest

from bigbucks.market.alphavantage import AlphaVantageProvider
from bigbucks.market.base import ProviderUnavailable, UnknownSymbol
from bigbucks.market.twelvedata import TwelveDataProvider
from bigbucks.market.yahoo import YahooDevProvider


def stub(provider, payload):
    provider.get_json = lambda url, params=None, **kw: payload  # type: ignore[method-assign]
    return provider


def test_twelvedata_quote_and_bars():
    p = stub(
        TwelveDataProvider("k"),
        {
            "symbol": "AAPL",
            "name": "Apple Inc",
            "exchange": "NASDAQ",
            "currency": "USD",
            "close": "189.84",
            "previous_close": "187.00",
            "timestamp": 1700000000,
            "is_market_open": False,
            "type": "Common Stock",
        },
    )
    q = p.quote("AAPL")
    assert q.price_cents == 18984 and q.previous_close_cents == 18700
    assert q.source == "twelvedata" and q.market_state == "closed"
    stub(p, {"status": "error", "code": 404, "message": "symbol not found"})
    with pytest.raises(UnknownSymbol):
        p.quote("ZZZZ")
    stub(p, {"status": "error", "code": 429, "message": "limit"})
    with pytest.raises(ProviderUnavailable):
        p.quote("AAPL")
    stub(
        p,
        {
            "values": [
                {
                    "datetime": "2024-01-03",
                    "open": "1",
                    "high": "2",
                    "low": "1",
                    "close": "1.50",
                    "volume": "10",
                }
            ]
        },
    )
    bars = p.daily_bars("AAPL", date(2024, 1, 1))
    assert bars[0].close_cents == 150


def test_alphavantage_quote():
    p = stub(
        AlphaVantageProvider("k"),
        {
            "Global Quote": {
                "01. symbol": "IBM",
                "05. price": "140.1200",
                "07. latest trading day": "2024-01-03",
                "08. previous close": "139.00",
            }
        },
    )
    q = p.quote("IBM")
    assert q.price_cents == 14012 and q.source == "alphavantage"


def test_yahoo_dev_quote():
    p = stub(
        YahooDevProvider(),
        {
            "chart": {
                "result": [
                    {
                        "meta": {
                            "symbol": "AAPL",
                            "currency": "USD",
                            "regularMarketPrice": 190.5,
                            "chartPreviousClose": 189.0,
                            "regularMarketTime": 1700000000,
                            "exchangeName": "NMS",
                            "instrumentType": "EQUITY",
                        },
                        "timestamp": [],
                        "indicators": {"quote": [{}]},
                    }
                ],
                "error": None,
            }
        },
    )
    q = p.quote("AAPL")
    assert q.price_cents == 19050 and q.source == "yahoo_dev"
    assert not p.licensed
