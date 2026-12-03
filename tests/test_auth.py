import threading
from datetime import timedelta

from conftest import PASSWORD, register
from sqlalchemy import select


def test_register_creates_deposit_and_session(client):
    response = register(client, email="Ada@Example.com", display_name="Ada")
    assert response.status_code == 201
    assert response.json["user"]["email"] == "ada@example.com"
    me = client.get("/api/v2/auth/me").json
    assert me["user"]["display_name"] == "Ada"
    activity = client.get("/api/v2/activity").json
    assert [e["kind"] for e in activity["entries"]] == ["deposit"]
    assert activity["entries"][0]["amount_cents"] == 100_000_00


def test_register_validation(client):
    client.application.config["RATE_LIMIT_REGISTRATION_PER_IP"] = 100
    assert register(client, email="bad").status_code == 400
    assert register(client, password="short").status_code == 400
    assert register(client, cash=5).status_code == 400
    assert register(client, cash=10.5).status_code == 400
    assert register(client).status_code == 201
    client.post("/api/v2/auth/logout")
    assert register(client).status_code == 409


def test_login_logout_and_unauthenticated(client, user):
    client.post("/api/v2/auth/logout")
    assert client.get("/api/v2/portfolio").status_code == 401
    bad = client.post("/api/v2/auth/login", json={"email": "ada@example.com", "password": "nope"})
    assert bad.status_code == 401
    ok = client.post("/api/v2/auth/login", json={"email": "ADA@example.com", "password": PASSWORD})
    assert ok.status_code == 200
    assert client.get("/api/v2/portfolio").status_code == 200


def test_login_throttling(client, user):
    client.post("/api/v2/auth/logout")
    for _ in range(5):
        client.post("/api/v2/auth/login", json={"email": "ada@example.com", "password": "wrong"})
    locked = client.post(
        "/api/v2/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
    )
    assert locked.status_code == 429


def test_logout_revokes_server_session(app, client, user):
    with client.session_transaction() as s:
        sid = s["sid"]
    client.post("/api/v2/auth/logout")
    other = app.test_client()
    with other.session_transaction() as s:
        s["sid"] = sid
    assert other.get("/api/v2/auth/me").json["user"] is None


def test_password_change_revokes_other_sessions(app, client, user):
    other = app.test_client()
    other.post("/api/v2/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert other.get("/api/v2/auth/me").json["user"] is not None
    wrong = client.post(
        "/api/v2/account/password",
        json={"current_password": "x", "new_password": "another-password"},
    )
    assert wrong.status_code == 403
    ok = client.post(
        "/api/v2/account/password",
        json={"current_password": PASSWORD, "new_password": "another-password"},
    )
    assert ok.status_code == 200
    assert client.get("/api/v2/auth/me").json["user"] is not None
    assert other.get("/api/v2/auth/me").json["user"] is None


def test_password_reset_unavailable_without_mail(client, user):
    r = client.post("/api/v2/auth/password-reset", json={"email": "ada@example.com"})
    assert r.status_code == 503


def test_password_reset_flow(app, client, user, monkeypatch):
    from bigbucks import mailer

    sent = []
    app.config["MAIL_BACKEND"] = "smtp"
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append(body))
    r = client.post("/api/v2/auth/password-reset", json={"email": "ada@example.com"})
    assert r.status_code == 202
    unknown = client.post("/api/v2/auth/password-reset", json={"email": "nobody@example.com"})
    assert unknown.status_code == 202
    assert len(sent) == 1
    assert "/reset-password#token=" in sent[0]
    assert "/reset-password?token=" not in sent[0]
    token = sent[0].split("token=")[1].split()[0]
    confirm = client.post(
        "/api/v2/auth/password-reset/confirm", json={"token": token, "password": "brand-new-pass"}
    )
    assert confirm.status_code == 200
    assert client.get("/api/v2/auth/me").json["user"] is None  # sessions revoked
    reuse = client.post(
        "/api/v2/auth/password-reset/confirm", json={"token": token, "password": "brand-new-pass2"}
    )
    assert reuse.status_code == 400
    login = client.post(
        "/api/v2/auth/login", json={"email": "ada@example.com", "password": "brand-new-pass"}
    )
    assert login.status_code == 200


def test_csrf_enforced(app, tmp_path):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    assert register(client).status_code == 400
    token = client.get("/api/v2/auth/me").json["csrf_token"]
    r = client.post(
        "/api/v2/auth/register",
        json={"email": "a@example.com", "password": PASSWORD, "starting_cash_cents": 100_000_00},
        headers={"X-CSRFToken": token},
    )
    assert r.status_code == 201


def test_registration_rejects_control_characters_in_email(client):
    assert register(client, email="ada\x00@example.com").status_code == 400


def test_expired_server_session_is_rejected(app, client, user):
    with client.session_transaction() as flask_session:
        sid = flask_session["sid"]
    with app.test_request_context():
        from bigbucks.auth import token_hash
        from bigbucks.db import get_session
        from bigbucks.models import UserSession, utcnow

        record = get_session().scalar(
            select(UserSession).where(UserSession.token_hash == token_hash(sid))
        )
        record.expires_at = utcnow() - timedelta(seconds=1)
        get_session().commit()
    assert client.get("/api/v2/auth/me").json["user"] is None


def test_only_latest_password_reset_token_is_valid(app, client, user, monkeypatch):
    from bigbucks import mailer

    sent = []
    app.config["MAIL_BACKEND"] = "smtp"
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append(body))
    assert (
        client.post("/api/v2/auth/password-reset", json={"email": "ada@example.com"}).status_code
        == 202
    )
    assert (
        client.post("/api/v2/auth/password-reset", json={"email": "ada@example.com"}).status_code
        == 202
    )
    assert len(sent) == 2
    first = sent[0].split("token=")[1].split()[0]
    second = sent[1].split("token=")[1].split()[0]
    stale = client.post(
        "/api/v2/auth/password-reset/confirm", json={"token": first, "password": "brand-new-pass"}
    )
    assert stale.status_code == 400
    current = client.post(
        "/api/v2/auth/password-reset/confirm", json={"token": second, "password": "brand-new-pass"}
    )
    assert current.status_code == 200


def test_concurrent_password_reset_confirm_consumes_once(app, client, user, monkeypatch):
    from bigbucks import mailer

    sent = []
    app.config["MAIL_BACKEND"] = "smtp"
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append(body))
    assert (
        client.post("/api/v2/auth/password-reset", json={"email": "ada@example.com"}).status_code
        == 202
    )
    token = sent[0].split("token=")[1].split()[0]
    barrier = threading.Barrier(3)
    responses = []

    def worker():
        threaded = app.test_client()
        barrier.wait()
        response = threaded.post(
            "/api/v2/auth/password-reset/confirm",
            json={"token": token, "password": "brand-new-pass"},
        )
        responses.append(response.status_code)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()
    assert sorted(responses) == [200, 400]


def test_registration_rejects_delete_control_in_display_name(client):
    r = client.post(
        "/api/v2/auth/register",
        json={"email": "del@example.com", "password": PASSWORD, "display_name": "bad\x7fname"},
    )
    assert r.status_code == 400


def test_validation_errors_expose_stable_codes_and_fields(client, user):
    client.application.config["RATE_LIMIT_REGISTRATION_PER_IP"] = 100
    bad_email = register(client, email="bad")
    assert bad_email.json["code"] == "invalid_email"
    assert bad_email.json["field"] == "email"

    weak_password = register(client, email="new@example.com", password="short")
    assert weak_password.json["code"] == "invalid_password"
    assert weak_password.json["field"] == "password"

    bad_name = register(client, email="name@example.com", display_name="bad\x7fname")
    assert bad_name.json["code"] == "invalid_display_name"
    assert bad_name.json["field"] == "display_name"

    bad_cash = register(client, email="cash@example.com", cash=5)
    assert bad_cash.json["code"] == "invalid_starting_cash"
    assert bad_cash.json["field"] == "starting_cash_cents"

    wrong_current = client.post(
        "/api/v2/account/password",
        json={"current_password": "wrong", "new_password": "another-password"},
    )
    assert wrong_current.status_code == 403
    assert wrong_current.json["code"] == "incorrect_password"
    assert wrong_current.json["field"] == "current_password"

    weak_new = client.post(
        "/api/v2/account/password",
        json={"current_password": PASSWORD, "new_password": "short"},
    )
    assert weak_new.json["code"] == "invalid_password"
    assert weak_new.json["field"] == "new_password"

    bad_new_email = client.post(
        "/api/v2/account/email", json={"current_password": PASSWORD, "email": "bad"}
    )
    assert bad_new_email.json["code"] == "invalid_email"
    assert bad_new_email.json["field"] == "email"
