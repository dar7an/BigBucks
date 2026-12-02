from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest
from conftest import order
from sqlalchemy import select

from bigbucks import ledger
from bigbucks.db import get_session
from bigbucks.market.service import Quote, get_quote
from bigbucks.models import LedgerEntry, User

STARTING_CASH = 100_000_00


def _quote(price_cents: int = 150_00) -> Quote:
    now = datetime.now(UTC)
    return Quote("AAPL", price_cents, None, "USD", "open", "test", now, now, False)


def test_rounding_direction_prevents_round_trip_cash_creation(client, user, provider):
    provider.prices["AAPL"] = 3
    client.application.config["QUOTE_TTL_SECONDS"] = 0

    buy = order(client, quantity="1")
    assert buy.status_code == 201
    assert buy.json["order"]["amount_cents"] == 3

    first = order(client, side="sell", quantity="0.5")
    second = order(client, side="sell", quantity="0.5")
    assert first.status_code == second.status_code == 201
    assert first.json["order"]["amount_cents"] == 1
    assert second.json["order"]["amount_cents"] == 1
    assert first.json["order"]["realized_pnl_cents"] == -1
    assert second.json["order"]["realized_pnl_cents"] == 0

    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["positions"] == []
    assert portfolio["cash_cents"] == STARTING_CASH - 1


def test_reset_history_reconstructs_only_current_epoch(client, user):
    assert order(client, quantity="10").status_code == 201
    reset = client.post(
        "/api/v2/account/reset", json={"confirm": True, "starting_cash_cents": 50_000_00}
    )
    assert reset.status_code == 200

    history = client.get("/api/v2/portfolio/history?range=all").json
    assert history["points"]
    assert history["points"][-1]["equity_cents"] == 50_000_00
    assert history["end_equity_cents"] == 50_000_00
    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["invested_cents"] == 0
    assert portfolio["equity_cents"] == 50_000_00
    assert client.get("/api/v2/activity").json["total"] == 1
    assert len(client.get("/api/v2/account/export").json["ledger"]) == 3


def test_order_service_rejects_uncommitted_request_work(app, client, user):
    with app.test_request_context():
        session = get_session()
        db_user = session.scalar(select(User).where(User.email == "ada@example.com"))
        assert db_user is not None
        db_user.display_name = "must stay pending"
        with pytest.raises(RuntimeError, match="without uncommitted work"):
            ledger.place_order(
                db_user.id,
                ledger.OrderRequest("AAPL", "buy", "shares", 1_000_000, None, "boundary-key-1"),
                _quote(),
            )
        session.rollback()
        assert db_user.display_name is None
        assert (
            session.scalar(
                select(LedgerEntry).where(LedgerEntry.idempotency_key == "boundary-key-1")
            )
            is None
        )


def test_order_service_rejects_flushed_but_uncommitted_work(app, client, user):
    with app.test_request_context():
        session = get_session()
        db_user = session.scalar(select(User).where(User.email == "ada@example.com"))
        assert db_user is not None
        db_user.display_name = "flushed pending write"
        session.flush()
        assert not session.dirty
        with pytest.raises(RuntimeError, match="without uncommitted work"):
            ledger.place_order(
                db_user.id,
                ledger.OrderRequest("AAPL", "buy", "shares", 1_000_000, None, "flushed-key-1"),
                _quote(),
            )
        session.rollback()
        assert db_user.display_name is None


def test_reset_service_rejects_uncommitted_request_work(app, client, user):
    with app.test_request_context():
        session = get_session()
        db_user = session.scalar(select(User).where(User.email == "ada@example.com"))
        assert db_user is not None
        db_user.display_name = "must stay pending"
        with pytest.raises(RuntimeError, match="without uncommitted work"):
            ledger.reset_portfolio(db_user.id, 10_000_00)
        session.rollback()
        assert db_user.display_name is None
        assert db_user.portfolio_epoch == 1


def test_market_cache_rejects_uncommitted_request_work(app, client, user, provider):
    with app.test_request_context():
        session = get_session()
        db_user = session.scalar(select(User).where(User.email == "ada@example.com"))
        assert db_user is not None
        db_user.display_name = "must stay pending"
        calls = provider.quote_calls
        with pytest.raises(RuntimeError, match="without uncommitted work"):
            get_quote("AAPL")
        assert provider.quote_calls == calls
        session.rollback()
        assert db_user.display_name is None


def _authenticated_client(app, source_client):
    client = app.test_client()
    with source_client.session_transaction() as source:
        sid = source["sid"]
    with client.session_transaction() as target:
        target["sid"] = sid
    return client


def _post_order_concurrently(app, client, payloads: list[dict]):
    quote = client.get(f"/api/v2/markets/{payloads[0]['ticker']}").json["quote"]
    for payload in payloads:
        payload.setdefault("reviewed_price_cents", quote["price_cents"])
        payload.setdefault("reviewed_as_of", quote["as_of"])
    barrier = threading.Barrier(len(payloads) + 1)
    responses = []

    def worker(payload: dict) -> None:
        threaded_client = _authenticated_client(app, client)
        barrier.wait()
        response = threaded_client.post("/api/v2/orders", json=payload)
        responses.append((response.status_code, response.get_json()))

    threads = [threading.Thread(target=worker, args=(payload,)) for payload in payloads]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()
    return responses


def test_concurrent_orders_cannot_overdraw_cash(app, client, user):
    assert client.get("/api/v2/markets/AAPL").status_code == 200
    payloads = [
        {
            "ticker": "AAPL",
            "side": "buy",
            "mode": "shares",
            "quantity": "400",
            "idempotency_key": f"overdraw-{index}-abcdef",
        }
        for index in range(2)
    ]
    responses = _post_order_concurrently(app, client, payloads)
    assert sorted(status for status, _body in responses) == [201, 422]
    assert any(body.get("code") == "insufficient_cash" for _status, body in responses)
    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["cash_cents"] == 40_000_00
    assert portfolio["positions"][0]["quantity"] == "400"


def test_concurrent_idempotent_retry_fills_once(app, client, user):
    assert client.get("/api/v2/markets/AAPL").status_code == 200
    payload = {
        "ticker": "AAPL",
        "side": "buy",
        "mode": "shares",
        "quantity": "1",
        "idempotency_key": "same-key-abcdef",
    }
    responses = _post_order_concurrently(app, client, [dict(payload), dict(payload)])
    assert sorted(status for status, _body in responses) == [200, 201]
    order_ids = {body["order"]["id"] for _status, body in responses}
    assert len(order_ids) == 1
    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["positions"][0]["quantity"] == "1"
    assert portfolio["cash_cents"] == STARTING_CASH - 150_00


def test_concurrent_idempotency_conflict_fills_once(app, client, user):
    assert client.get("/api/v2/markets/AAPL").status_code == 200
    base = {
        "ticker": "AAPL",
        "side": "buy",
        "mode": "shares",
        "idempotency_key": "conflict-key-abc",
    }
    responses = _post_order_concurrently(
        app,
        client,
        [{**base, "quantity": "1"}, {**base, "quantity": "2"}],
    )
    assert sorted(status for status, _body in responses) == [201, 409]
    created = next(body["order"] for status, body in responses if status == 201)
    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["positions"][0]["quantity_micros"] == created["quantity_micros"]
    activity = client.get("/api/v2/activity").json
    assert sum(1 for entry in activity["entries"] if entry["kind"] == "buy") == 1


def _integrity_replay_result(app, user, monkeypatch, quantity_micros: int):
    with app.test_request_context():
        session = get_session()
        db_user = session.scalar(select(User).where(User.email == "ada@example.com"))
        assert db_user is not None
        original_find = ledger.find_idempotent
        calls = 0

        def skip_first_lookup(user_id: int, key: str):
            nonlocal calls
            calls += 1
            if calls == 1:
                return None
            return original_find(user_id, key)

        monkeypatch.setattr(ledger, "find_idempotent", skip_first_lookup)
        return ledger.place_order(
            db_user.id,
            ledger.OrderRequest("AAPL", "buy", "shares", quantity_micros, None, "integrity-key-1"),
            _quote(),
        )


def test_integrity_error_replay_path_returns_existing_entry(app, client, user, monkeypatch):
    assert order(client, key="integrity-key-1", quantity="1").status_code == 201
    entry, replayed = _integrity_replay_result(app, user, monkeypatch, 1_000_000)
    assert replayed is True
    assert entry.idempotency_key == "integrity-key-1"
    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["positions"][0]["quantity"] == "1"


def test_integrity_error_conflict_path_rejects_mismatched_order(app, client, user, monkeypatch):
    assert order(client, key="integrity-key-1", quantity="1").status_code == 201
    with pytest.raises(ledger.IdempotencyConflict):
        _integrity_replay_result(app, user, monkeypatch, 2_000_000)
    portfolio = client.get("/api/v2/portfolio").json
    assert portfolio["positions"][0]["quantity"] == "1"
