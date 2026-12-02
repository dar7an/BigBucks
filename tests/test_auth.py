from conftest import PASSWORD, register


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
