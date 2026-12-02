import csv
import io
from datetime import UTC, datetime, timedelta

from conftest import PASSWORD, order

from bigbucks.market.base import ProviderBar


def test_search_and_market_detail(client, user):
    r = client.get("/api/v2/search?q=aa").json
    assert r["results"][0]["symbol"] == "AAPL"
    assert r["results"][0]["sector"] == "Technology"
    order(client, quantity="2")
    d = client.get("/api/v2/markets/aapl?range=1m").json
    assert d["quote"]["price_cents"] == 150_00
    for key in ("source", "currency", "market_state", "as_of", "stale"):
        assert key in d["quote"]
    assert d["instrument"]["name"] == "AAPL Inc."
    assert d["series"]["points"]
    assert d["position"]["quantity"] == "2"
    assert "news" not in d and "fundamentals" not in d
    assert client.get("/api/v2/markets/ZZZZ").status_code == 404


def test_market_provider_down_without_cache(client, user, provider):
    provider.fail = True
    assert client.get("/api/v2/markets/AAPL").status_code == 503
    assert client.get("/api/v2/search?q=a").status_code == 503


def test_day_pnl(client, user):
    order(client, quantity="1")
    p = client.get("/api/v2/portfolio").json
    # bought today at 150, so day P&L is 0 even though previous close was 148
    assert p["day_pnl_cents"] == 0
    assert p["equity_cents"] == 100_000_00


def test_history_reconstruction_vs_spy(client, user, provider):
    today = datetime.now(UTC).date()
    days = [today - timedelta(days=i) for i in range(40, -1, -1)]
    days = [d for d in days if d.weekday() < 5]
    provider.bars["SPY"] = [
        ProviderBar(d, None, None, None, 400_00 + i * 100, 400_00 + i * 100, 1)
        for i, d in enumerate(days)
    ]
    provider.bars["AAPL"] = [ProviderBar(d, None, None, None, 150_00, 150_00, 1) for d in days]
    order(client, quantity="10")
    h = client.get("/api/v2/portfolio/history?range=1m").json
    assert h["benchmark"] == "SPY"
    assert h["points"]
    last = h["points"][-1]
    assert last["equity_cents"] == 100_000_00
    assert last["benchmark_cents"] == h["points"][0]["equity_cents"]  # same-day start
    assert client.get("/api/v2/portfolio/history?range=bad").status_code == 400


def test_activity_pagination_and_csv(client, user):
    for _ in range(3):
        order(client, quantity="0.1")
    a = client.get("/api/v2/activity?page=1").json
    assert a["total"] == 4
    assert a["entries"][0]["kind"] == "buy"
    r = client.get("/api/v2/activity/export.csv")
    assert r.mimetype == "text/csv"
    rows = list(csv.DictReader(io.StringIO(r.get_data(as_text=True))))
    assert len(rows) == 4
    assert rows[1]["quantity"] == "0.1"
    assert rows[1]["amount"] == "-15.00"


def test_reset_export_delete(client, user):
    order(client, quantity="1")
    assert client.post("/api/v2/account/reset", json={}).status_code == 400
    r = client.post(
        "/api/v2/account/reset", json={"confirm": True, "starting_cash_cents": 50_000_00}
    )
    assert r.status_code == 200
    assert r.json["portfolio"]["cash_cents"] == 50_000_00
    assert r.json["portfolio"]["positions"] == []
    assert client.get("/api/v2/activity").json["total"] == 1
    export = client.get("/api/v2/account/export").json
    assert len(export["ledger"]) == 3  # history retained across epochs
    assert client.delete("/api/v2/account", json={"current_password": "x"}).status_code == 403
    assert client.delete("/api/v2/account", json={"current_password": PASSWORD}).status_code == 200
    assert client.get("/api/v2/auth/me").json["user"] is None
    login = client.post(
        "/api/v2/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
    )
    assert login.status_code == 401


def test_change_email_and_profile(client, user):
    r = client.post(
        "/api/v2/account/email", json={"current_password": PASSWORD, "email": "new@example.com"}
    )
    assert r.json["user"]["email"] == "new@example.com"
    r = client.patch("/api/v2/account", json={"display_name": "Ada L"})
    assert r.json["user"]["display_name"] == "Ada L"


def test_search_cache_and_rate_limit(client, user, provider, monkeypatch):
    calls = 0
    original = provider.search

    def counted(query):
        nonlocal calls
        calls += 1
        return original(query)

    monkeypatch.setattr(provider, "search", counted)
    assert client.get("/api/v2/search?q=aa").status_code == 200
    assert client.get("/api/v2/search?q=aa").status_code == 200
    assert calls == 1

    client.application.config["RATE_LIMIT_SEARCH_PER_USER"] = 1
    limited = client.get("/api/v2/search?q=sp")
    assert limited.status_code == 429
    assert limited.json["code"] == "rate_limited"


def test_activity_filter_is_server_side(client, user):
    order(client, quantity="0.1")
    filtered = client.get("/api/v2/activity?type=deposit").json
    assert filtered["total"] == 1
    assert [entry["kind"] for entry in filtered["entries"]] == ["deposit"]


def test_export_bound(client, user):
    client.application.config["EXPORT_MAX_ENTRIES"] = 0
    assert client.get("/api/v2/activity/export.csv").status_code == 413
    assert client.get("/api/v2/account/export").status_code == 413


def test_immutable_hashed_static_asset_and_access_log_format(client):
    from pathlib import Path

    asset_dir = Path(client.application.static_folder or "") / "app" / "assets"
    if asset_dir.exists():
        hashed = next(
            (
                p
                for p in asset_dir.iterdir()
                if "-CMaYQkll" in p.name or len(p.stem.split("-")[-1]) >= 8
            ),
            None,
        )
        if hashed is not None:
            response = client.get(f"/static/app/assets/{hashed.name}")
            assert response.headers.get("Cache-Control") == "public, max-age=31536000, immutable"
            response.get_data()
            response.close()
    dockerfile = Path("Dockerfile").read_text()
    assert "--access-logformat" in dockerfile
    assert "%(U)s" in dockerfile
    assert "%(r)s" not in dockerfile


def test_corporate_action_flag_freezes_position(client, user, app):
    from datetime import UTC, datetime

    from bigbucks.db import get_session
    from bigbucks.models import Instrument

    assert order(client, quantity="1").status_code == 201
    with app.test_request_context():
        session = get_session()
        instrument = session.get(Instrument, "AAPL") or Instrument(ticker="AAPL")
        instrument.corporate_action_event_date = datetime.now(UTC).date()
        instrument.corporate_action_reason = "possible split-like price discontinuity (2)"
        session.add(instrument)
        session.commit()
    blocked = order(client, quantity="1")
    assert blocked.status_code == 409
    assert blocked.json["code"] == "corporate_action_frozen"
    position = client.get("/api/v2/portfolio").json["positions"][0]
    assert position["corporate_action_frozen"] is True
