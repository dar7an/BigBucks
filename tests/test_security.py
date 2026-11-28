from __future__ import annotations

from bigbucks import create_app
from bigbucks.db import init_db


def test_security_headers_present(client, auth):
    auth.login()
    res = client.get("/home")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    csp = res.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "cdn.jsdelivr.net" not in csp


def test_login_throttles_repeated_failures(client):
    for _ in range(5):
        res = client.post(
            "/auth/login",
            data={"username": "alice", "password": "wrong-password"},
        )
        assert res.status_code == 200
    res = client.post(
        "/auth/login",
        data={"username": "alice", "password": "wrong-password"},
    )
    assert res.status_code == 429
    assert b"Too many failed attempts" in res.data


def test_password_change_invalidates_other_sessions(client, app, auth):
    other = app.test_client()
    auth.login()
    other.post(
        "/auth/login",
        data={"username": "alice", "password": "alicepass"},
        follow_redirects=True,
    )
    res = client.post(
        "/account/",
        data={
            "intent": "password",
            "current_password": "alicepass",
            "password": "brand-new-password",
            "password_confirm": "brand-new-password",
        },
        follow_redirects=True,
    )
    assert b"Other sessions have been signed out" in res.data
    assert other.get("/home").status_code == 302
    assert client.get("/home").status_code == 200


def test_email_change_requires_password(client, auth):
    auth.login()
    res = client.post(
        "/account/",
        data={
            "intent": "email",
            "email": "alice-new@example.com",
        },
        follow_redirects=True,
    )
    assert b"Current password is incorrect" in res.data
    res = client.post(
        "/account/",
        data={
            "intent": "email",
            "email": "alice-new@example.com",
            "email_current_password": "alicepass",
        },
        follow_redirects=True,
    )
    assert b"Email updated" in res.data


def test_csrf_blocks_missing_token(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "csrf.db"),
            "SECRET_KEY": "test-secret-key-not-dev",
            "WTF_CSRF_ENABLED": True,
            "MARKET_DATA_SOURCE": "fixture",
        }
    )
    with app.app_context():
        init_db()
    client = app.test_client()
    res = client.post(
        "/auth/login", data={"username": "alice", "password": "alicepass"}, follow_redirects=True
    )
    assert b"This form expired" in res.data
