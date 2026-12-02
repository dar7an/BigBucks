from conftest import order


def portfolio(client):
    return client.get("/api/v2/portfolio").json


def test_fractional_buy_and_sell_exact(client, user):
    r = order(client, quantity="1.5")
    assert r.status_code == 201, r.json
    assert r.json["order"]["amount_cents"] == 225_00
    p = portfolio(client)
    assert p["cash_cents"] == 100_000_00 - 225_00
    pos = p["positions"][0]
    assert pos["quantity_micros"] == 1_500_000
    assert pos["avg_cost_cents"] == 150_00
    assert pos["market_value_cents"] == 225_00

    sell = order(client, side="sell", quantity="0.5")
    assert sell.status_code == 201
    assert sell.json["order"]["realized_pnl_cents"] == 0
    p = portfolio(client)
    assert p["positions"][0]["quantity"] == "1"
    assert p["positions"][0]["cost_cents"] == 150_00
    assert p["cash_cents"] == 100_000_00 - 150_00


def test_dollar_order(client, user, provider):
    r = order(client, ticker="BRK.B", mode="dollars", amount_cents=100_00)
    assert r.status_code == 201, r.json
    o = r.json["order"]
    assert o["amount_cents"] <= 100_00
    assert o["quantity_micros"] == 100_00 * 1_000_000 // 333_33
    p = portfolio(client)
    assert p["cash_cents"] == 100_000_00 - o["amount_cents"]


def test_sell_all_realizes_pnl_and_closes_position(client, user, provider):
    order(client, quantity="2")
    provider.prices["AAPL"] = 160_00
    client.application.config["QUOTE_TTL_SECONDS"] = 0
    r = order(client, side="sell", quantity="2")
    assert r.json["order"]["realized_pnl_cents"] == 20_00
    p = portfolio(client)
    assert p["positions"] == []
    assert p["cash_cents"] == 100_000_00 + 20_00


def test_insufficient_cash_and_shares(client, user):
    assert order(client, quantity="1000").json["code"] == "insufficient_cash"
    assert order(client, side="sell", quantity="1").json["code"] == "insufficient_shares"
    order(client, quantity="1")
    assert order(client, side="sell", quantity="1.000001").status_code == 422


def test_order_validation(client, user):
    assert order(client, quantity="0").status_code == 400
    assert order(client, quantity="1.1234567").status_code == 400
    assert order(client, mode="dollars", amount_cents=0).status_code == 400
    assert order(client, mode="dollars", amount_cents=1.5).status_code == 400
    assert order(client, mode="limit", quantity="1").status_code == 400
    assert order(client, side="short", quantity="1").status_code == 400
    assert order(client, ticker="BAD TICKER", quantity="1").status_code == 400
    assert order(client, ticker="ZZZZ", quantity="1").status_code == 404
    assert order(client, key="short", quantity="1").status_code == 400
    assert order(client, mode="dollars", amount_cents=10_000_000_01).status_code == 400


def test_idempotent_replay(client, user, provider):
    first = order(client, key="order-key-123", quantity="1")
    assert first.status_code == 201
    calls = provider.quote_calls
    again = order(client, key="order-key-123", quantity="1")
    assert again.status_code == 200
    assert again.json["replayed"] is True
    assert again.json["order"]["id"] == first.json["order"]["id"]
    assert provider.quote_calls == calls
    assert portfolio(client)["positions"][0]["quantity"] == "1"
    conflict = order(client, key="order-key-123", quantity="2")
    assert conflict.status_code == 409


def test_order_requires_fresh_quote(client, user, provider):
    client.get("/api/v2/markets/AAPL")
    client.application.config["QUOTE_TTL_SECONDS"] = 0
    provider.fail = True
    r = order(client, quantity="1")
    assert r.status_code == 503
    assert r.json["code"] == "market_data_unavailable"
    assert portfolio(client)["cash_cents"] == 100_000_00
    detail = client.get("/api/v2/markets/AAPL").json
    assert detail["quote"]["stale"] is True


def test_quote_cache_used_within_ttl(client, user, provider):
    client.get("/api/v2/markets/AAPL")
    calls = provider.quote_calls
    order(client, quantity="1")
    assert provider.quote_calls == calls


def test_ledger_is_append_only(app, client, user):
    import pytest
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from bigbucks.db import get_engine

    with app.app_context(), get_engine().connect() as conn, pytest.raises(DBAPIError):
        conn.execute(text("UPDATE ledger_entries SET cash_delta_cents = 1"))


def test_changed_quote_rejected_with_409(client, user, provider):
    detail = client.get("/api/v2/markets/AAPL").json
    reviewed = detail["quote"]
    provider.prices["AAPL"] = 151_00
    client.application.config["QUOTE_TTL_SECONDS"] = 0
    r = order(
        client,
        quantity="1",
        reviewed_price_cents=reviewed["price_cents"],
        reviewed_as_of=reviewed["as_of"],
    )
    assert r.status_code == 409
    assert r.json["code"] == "quote_changed"
    assert client.get("/api/v2/portfolio").json["positions"] == []


def test_order_rate_limit_returns_json_429(client, user):
    client.application.config["RATE_LIMIT_ORDER_PER_USER"] = 2
    order(client, quantity="0.1")
    order(client, quantity="0.1")
    r = order(client, quantity="0.1")
    assert r.status_code == 429
    assert r.json["code"] == "rate_limited"
    assert "Retry-After" in r.headers


def test_unsupported_instrument_rejected(client, user, provider, monkeypatch):
    from dataclasses import replace

    original = provider.quote

    def mutual_fund_quote(ticker):
        return replace(original(ticker), instrument_type="MUTUALFUND")

    monkeypatch.setattr(provider, "quote", mutual_fund_quote)
    client.application.config["QUOTE_TTL_SECONDS"] = 0
    r = order(client, quantity="1")
    assert r.status_code == 422
    assert r.json["code"] == "unsupported_instrument"
    assert client.get("/api/v2/portfolio").json["positions"] == []
