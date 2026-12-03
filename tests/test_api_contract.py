"""API v2 response-shape contract checks at the public HTTP seam."""

from __future__ import annotations

from conftest import order, register

NULL_STR = (str, type(None))
NULL_INT = (int, type(None))
NUMBER = (int, float)

USER = {
    "id": int,
    "email": str,
    "display_name": NULL_STR,
    "starting_cash_cents": int,
    "created_at": str,
}

POSITION = {
    "ticker": str,
    "name": NULL_STR,
    "quantity": str,
    "quantity_micros": int,
    "price_cents": NULL_INT,
    "previous_close_cents": NULL_INT,
    "market_value_cents": int,
    "cost_cents": int,
    "avg_cost_cents": int,
    "unrealized_pnl_cents": NULL_INT,
    "day_pnl_cents": int,
    "weight_pct": NUMBER,
    "price_as_of": NULL_STR,
    "price_source": NULL_STR,
    "stale": bool,
    "corporate_action_frozen": bool,
}

MARKET_POSITION = {key: spec for key, spec in POSITION.items() if key != "weight_pct"}

QUOTE = {
    "ticker": str,
    "price_cents": int,
    "previous_close_cents": NULL_INT,
    "change_cents": NULL_INT,
    "change_pct": NUMBER + (type(None),),
    "currency": str,
    "market_state": str,
    "source": str,
    "as_of": str,
    "fetched_at": str,
    "latency": str,
    "time_basis": str,
    "stale": bool,
}

ORDER_ENTRY = {
    "id": int,
    "kind": str,
    "ticker": NULL_STR,
    "name": NULL_STR,
    "quantity": NULL_STR,
    "quantity_micros": NULL_INT,
    "price_cents": NULL_INT,
    "amount_cents": int,
    "cash_delta_cents": int,
    "cash_after_cents": int,
    "realized_pnl_cents": NULL_INT,
    "order_mode": NULL_STR,
    "requested_amount_cents": NULL_INT,
    "quote_source": NULL_STR,
    "quote_as_of": NULL_STR,
    "created_at": str,
}

PORTFOLIO = {
    "cash_cents": int,
    "invested_cents": int,
    "cost_basis_cents": int,
    "equity_cents": int,
    "starting_cash_cents": int,
    "total_pnl_cents": int,
    "total_pnl_pct": NUMBER,
    "unrealized_pnl_cents": int,
    "day_pnl_cents": int,
    "positions": [POSITION],
    "stale": bool,
}


def assert_shape(value, spec, path="$"):
    if isinstance(spec, dict):
        assert isinstance(value, dict), path
        assert set(value) == set(spec), f"{path} keys: {sorted(value)} != {sorted(spec)}"
        for key, child in spec.items():
            assert_shape(value[key], child, f"{path}.{key}")
    elif isinstance(spec, list):
        assert isinstance(value, list), path
        assert value, f"{path} must include at least one contract example row"
        for index, item in enumerate(value):
            assert_shape(item, spec[0], f"{path}[{index}]")
    else:
        types = spec if isinstance(spec, tuple) else (spec,)
        if int in types and isinstance(value, bool):
            raise AssertionError(f"{path} must not be a boolean")
        assert isinstance(value, types), f"{path} must be {types}, got {type(value)}"


def test_auth_response_contract(client):
    created = register(client, display_name="Ada")
    assert created.status_code == 201
    assert_shape(created.json, {"user": USER, "csrf_token": str})

    me = client.get("/api/v2/auth/me")
    assert me.status_code == 200
    assert_shape(
        me.json,
        {"user": USER, "csrf_token": str, "password_reset_available": bool},
    )

    client.post("/api/v2/auth/logout")
    signed_out = client.get("/api/v2/auth/me")
    assert_shape(
        signed_out.json,
        {"user": type(None), "csrf_token": str, "password_reset_available": bool},
    )


def test_trading_response_contract(client, user):
    order_response = order(client, quantity="1.5")
    assert order_response.status_code == 201
    assert_shape(
        order_response.json,
        {"order": ORDER_ENTRY, "replayed": bool, "fill_policy": str},
    )
    assert order_response.json["order"]["kind"] in {"buy", "sell", "deposit", "adjustment"}
    assert "delayed" not in client.get("/api/v2/markets/AAPL").json["quote"]

    portfolio = client.get("/api/v2/portfolio")
    assert portfolio.status_code == 200
    assert_shape(portfolio.json, PORTFOLIO)

    market = client.get("/api/v2/markets/AAPL?range=1y")
    assert market.status_code == 200
    assert_shape(
        market.json,
        {
            "instrument": {
                "ticker": str,
                "name": NULL_STR,
                "exchange": NULL_STR,
                "type": NULL_STR,
                "currency": NULL_STR,
                "sector": NULL_STR,
                "industry": NULL_STR,
            },
            "quote": QUOTE,
            "series": {
                "range": str,
                "points": [{"date": str, "close_cents": int}],
                "stale": bool,
            },
            "position": MARKET_POSITION,
            "cash_cents": int,
        },
    )

    activity = client.get("/api/v2/activity?page=1&type=all")
    assert activity.status_code == 200
    assert_shape(
        activity.json,
        {
            "entries": [ORDER_ENTRY],
            "page": int,
            "page_size": int,
            "total": int,
            "has_next": bool,
            "has_previous": bool,
        },
    )
