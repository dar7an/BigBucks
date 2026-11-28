"""Contract tests for the JSON API used by the Astryx interface."""


def login(client, username="alice", password="alicepass"):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_auth_me_login_logout(client):
    anon = client.get("/api/v1/auth/me")
    assert anon.status_code == 200
    assert anon.get_json()["user"] is None
    assert anon.get_json()["csrf_token"]

    bad = login(client, password="wrong-password")
    assert bad.status_code == 401

    good = login(client)
    assert good.status_code == 200
    assert good.get_json()["user"]["username"] == "alice"
    assert client.get("/api/v1/portfolio").status_code == 200

    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/portfolio").status_code == 401


def test_api_register_validation_and_success(client):
    invalid = client.post("/api/v1/auth/register", json={"username": "x"})
    assert invalid.status_code == 400
    valid = client.post(
        "/api/v1/auth/register",
        json={
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "email": "new@example.com",
            "password": "strongpass1",
        },
    )
    assert valid.status_code == 200
    assert login(client, "newuser", "strongpass1").status_code == 200


def test_portfolio_quote_series_and_compare(client):
    assert login(client).status_code == 200
    portfolio = client.get("/api/v1/portfolio").get_json()
    assert portfolio["cash"] > 0
    assert portfolio["equity"] >= portfolio["cash"]
    assert isinstance(portfolio["positions"], list)

    tickers = client.get("/api/v1/tickers").get_json()["tickers"]
    assert "AAPL" in tickers

    quote = client.get("/api/v1/quote/AAPL").get_json()
    assert quote["ticker"] == "AAPL"
    assert quote["last"] > 0
    assert "overview" in quote

    series = client.get("/api/v1/series/AAPL").get_json()
    assert len(series["dates"]) == len(series["adj_close"]) == len(series["cumulative"])
    assert series["cumulative"][0] == 0

    compare = client.get("/api/v1/compare/AAPL").get_json()
    assert compare["ticker"] == "AAPL"
    assert compare["benchmark"] == "SPY"
    assert compare["dates"]

    missing = client.get("/api/v1/quote/NOPE")
    assert missing.status_code in {400, 404}


def test_trade_validation_execution_and_history(client):
    assert login(client).status_code == 200
    invalid = client.post("/api/v1/trade", json={"ticker": "AAPL", "quantity": "0", "side": "buy"})
    assert invalid.status_code == 400

    before = client.get("/api/v1/portfolio").get_json()
    response = client.post("/api/v1/trade", json={"ticker": "AAPL", "quantity": "1", "side": "buy"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["trade"]["ticker"] == "AAPL"
    assert payload["portfolio"]["cash"] < before["cash"]

    history = client.get("/api/v1/history").get_json()
    assert history["trades"]
    assert history["trades"][0]["ticker"] == "AAPL"


def test_metrics_requires_two_holdings_and_returns_report(client):
    assert login(client).status_code == 200
    response = client.get("/api/v1/metrics")
    if response.status_code == 422:
        assert (
            client.post(
                "/api/v1/trade", json={"ticker": "AAPL", "quantity": "1", "side": "buy"}
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/trade", json={"ticker": "NVDA", "quantity": "1", "side": "buy"}
            ).status_code
            == 200
        )
        response = client.get("/api/v1/metrics")
    assert response.status_code == 200
    metrics = response.get_json()
    assert metrics["tickers"]
    assert len(metrics["correlation_matrix"]) == len(metrics["tickers"])
    assert metrics["returns_volatilities"]


def test_account_password_required(client):
    assert login(client).status_code == 200
    forbidden = client.post(
        "/api/v1/account",
        json={"intent": "email", "email": "changed@example.com", "current_password": "wrong"},
    )
    assert forbidden.status_code == 403
    allowed = client.post(
        "/api/v1/account",
        json={"intent": "email", "email": "changed@example.com", "current_password": "alicepass"},
    )
    assert allowed.status_code == 200


def test_admin_endpoints_enforce_role(client):
    assert login(client).status_code == 200
    assert client.get("/api/v1/admin/summary").status_code == 403
    client.post("/api/v1/auth/logout")

    assert login(client, "admin", "adminpass").status_code == 200
    summary = client.get("/api/v1/admin/summary")
    assert summary.status_code == 200
    assert "users" in summary.get_json()
    assert client.get("/api/v1/admin/holdings").status_code == 200


def test_api_csrf_failure_is_json(tmp_path):
    from bigbucks import create_app
    from bigbucks.db import init_db

    app = create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "api-csrf.db"),
            "SECRET_KEY": "test-secret-key-not-dev",
            "WTF_CSRF_ENABLED": True,
            "MARKET_DATA_SOURCE": "fixture",
            "SEED_DEMO_USERS": True,
        }
    )
    with app.app_context():
        init_db()
    response = app.test_client().post(
        "/api/v1/auth/login", json={"username": "alice", "password": "alicepass"}
    )
    assert response.status_code == 400
    assert response.is_json
    assert "expired" in response.get_json()["error"]
