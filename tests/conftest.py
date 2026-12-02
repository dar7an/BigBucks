from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
import sqlalchemy as sa

from bigbucks import create_app
from bigbucks.market.base import (
    MarketDataProvider,
    ProviderBar,
    ProviderQuote,
    ProviderUnavailable,
    SearchResult,
    UnknownSymbol,
)

PASSWORD = "correct-horse-battery"


class FakeProvider(MarketDataProvider):
    """Deterministic in-memory provider; tests mutate prices/failures directly."""

    name = "test"
    licensed = False

    def __init__(self) -> None:
        self.prices = {"AAPL": 150_00, "SPY": 400_00, "BRK.B": 333_33}
        self.previous = {"AAPL": 148_00, "SPY": 398_00, "BRK.B": 330_00}
        self.fail = False
        self.quote_calls = 0
        self.as_of = datetime.now(UTC) - timedelta(minutes=15)
        self.bars: dict[str, list[ProviderBar]] = {}

    def quote(self, ticker: str) -> ProviderQuote:
        self.quote_calls += 1
        if self.fail:
            raise ProviderUnavailable("provider down")
        if ticker not in self.prices:
            raise UnknownSymbol(f"{ticker} was not found.")
        return ProviderQuote(
            ticker=ticker,
            price_cents=self.prices[ticker],
            previous_close_cents=self.previous.get(ticker),
            currency="USD",
            market_state="open",
            as_of=self.as_of,
            source=self.name,
            latency="unknown",
            time_basis="provider_timestamp",
            name=f"{ticker} Inc.",
            exchange="NASDAQ",
            instrument_type="EQUITY",
        )

    def daily_bars(self, ticker: str, start: date) -> list[ProviderBar]:
        if self.fail:
            raise ProviderUnavailable("provider down")
        if ticker not in self.prices:
            raise UnknownSymbol(ticker)
        if ticker in self.bars:
            return [b for b in self.bars[ticker] if b.date >= start]
        today = datetime.now(UTC).date()
        out = []
        day = start
        while day <= today:
            if day.weekday() < 5:
                p = self.prices[ticker]
                out.append(ProviderBar(day, p, p, p, p, p, 1000))
            day += timedelta(days=1)
        return out

    def search(self, query: str) -> list[SearchResult]:
        if self.fail:
            raise ProviderUnavailable("provider down")
        q = query.upper()
        return [
            SearchResult(t, f"{t} Inc.", "NASDAQ", "EQUITY", "USD", "Technology", None)
            for t in self.prices
            if q in t
        ]


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


def _database_url(tmp_path) -> str:
    """TEST_DATABASE_URL runs the suite against Postgres; each test gets a fresh schema."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        return f"sqlite:///{tmp_path / 'test.db'}"
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.execute(sa.text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    engine.dispose()
    return url


@pytest.fixture
def app(tmp_path, provider):
    app = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SECRET_KEY": "test-" + "x" * 40,
            "DATABASE_URL": _database_url(tmp_path),
            "AUTO_MIGRATE": True,
            "MARKET_DATA_PROVIDER": "fixture",
            "MARKET_DATA_PROVIDER_INSTANCE": provider,
            "MAIL_BACKEND": "disabled",
        }
    )
    yield app
    app.extensions["bigbucks_engine"].dispose()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import requests

    def blocked(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr(requests.Session, "request", blocked)


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, email="ada@example.com", password=PASSWORD, cash=100_000_00, **extra):
    return client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": password, "starting_cash_cents": cash, **extra},
    )


@pytest.fixture
def user(client):
    response = register(client)
    assert response.status_code == 201, response.json
    return response.json["user"]


def order(client, ticker="AAPL", side="buy", mode="shares", key=None, **fields):
    body = {
        "ticker": ticker,
        "side": side,
        "mode": mode,
        "idempotency_key": key or uuid.uuid4().hex,
    }
    body.update(fields)
    if "reviewed_price_cents" not in body or "reviewed_as_of" not in body:
        provider = client.application.config.get("MARKET_DATA_PROVIDER_INSTANCE")
        price = getattr(provider, "prices", {}).get(ticker.upper(), 1)
        as_of = getattr(provider, "as_of", datetime.now(UTC))
        body.setdefault("reviewed_price_cents", price)
        body.setdefault("reviewed_as_of", as_of.isoformat())
    return client.post("/api/v2/orders", json=body)
