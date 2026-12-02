"""Adapter parsing tests against recorded payload shapes; no network."""

from datetime import UTC, date, datetime

import pytest

from bigbucks.market.alphavantage import AlphaVantageProvider
from bigbucks.market.base import ProviderBar, ProviderQuote, ProviderUnavailable, UnknownSymbol
from bigbucks.market.service import get_quote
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
    assert not p.production_eligible


def test_twelvedata_requests_unadjusted_daily_bars():
    provider = TwelveDataProvider("k")
    seen = {}

    def fake_get_json(url, params=None, **kwargs):
        seen.update(params or {})
        return {"values": []}

    provider.get_json = fake_get_json  # type: ignore[method-assign]
    provider.daily_bars("AAPL", date(2024, 1, 1))
    assert seen["adjust"] == "none"


def test_yahoo_bars_use_raw_close_for_adjusted_field():
    provider = YahooDevProvider()
    provider.get_json = lambda url, params=None, **kw: {  # type: ignore[method-assign]
        "chart": {
            "result": [
                {
                    "meta": {"symbol": "AAPL", "gmtoffset": 0},
                    "timestamp": [1704153600],
                    "indicators": {
                        "quote": [
                            {"open": [1], "high": [2], "low": [1], "close": [10], "volume": [5]}
                        ],
                        "adjclose": [{"adjclose": [7]}],
                    },
                }
            ],
            "error": None,
        }
    }
    bars = provider.daily_bars("AAPL", date(2024, 1, 1))
    assert bars[0].close_cents == 1000
    assert bars[0].adj_close_cents == 1000


def test_provider_returning_wrong_symbol_is_rejected(app, provider, monkeypatch):
    now = datetime.now(UTC)
    monkeypatch.setattr(
        provider,
        "quote",
        lambda ticker: ProviderQuote("MSFT", 100, None, "USD", "open", now, "test"),
    )
    with app.test_request_context(), pytest.raises(ProviderUnavailable, match="wrong symbol"):
        get_quote("AAPL")


def test_provider_returning_duplicate_bars_is_rejected(app, provider, monkeypatch):
    day = date(2024, 1, 2)
    duplicate = ProviderBar(day, 100, 100, 100, 100, 100, 1)
    monkeypatch.setattr(provider, "daily_bars", lambda ticker, start: [duplicate, duplicate])
    with app.test_request_context():
        from bigbucks.market.service import get_bars

        with pytest.raises(ProviderUnavailable, match="duplicate bars"):
            get_bars("AAPL", day)


def test_twelvedata_thread_local_sessions_keep_auth_header():
    provider = TwelveDataProvider("secret-key")
    first = provider.http
    assert first.headers["Authorization"] == "apikey secret-key"
    provider._local.session = None
    second = provider.http
    assert second is not first
    assert second.headers["Authorization"] == "apikey secret-key"


def test_malformed_provider_payloads_are_unavailable_not_500s():
    twelve = TwelveDataProvider("k")
    twelve.get_json = lambda url, params=None, **kw: {
        "values": [{"datetime": "2024-01-02", "close": "1", "volume": "bad"}]
    }  # type: ignore[method-assign]
    with pytest.raises(ProviderUnavailable, match="invalid response"):
        twelve.daily_bars("AAPL", date(2024, 1, 1))

    yahoo = YahooDevProvider()
    yahoo.get_json = lambda url, params=None, **kw: ["not", "a", "chart"]  # type: ignore[method-assign]
    with pytest.raises(ProviderUnavailable, match="invalid response"):
        yahoo.quote("AAPL")
