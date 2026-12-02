import pytest

from bigbucks import ConfigurationError, create_app


def test_health_and_ready(client):
    assert client.get("/healthz").json == {"status": "ok"}
    r = client.get("/readyz")
    assert r.status_code == 200 and r.json["status"] == "ready"


def test_spa_routes_and_exclusions(app, client, tmp_path, monkeypatch):
    index = tmp_path / "static" / "app" / "index.html"
    index.parent.mkdir(parents=True)
    index.write_text("<div id=root></div>")
    monkeypatch.setattr(app, "static_folder", str(tmp_path / "static"))
    for path in ["/", "/markets", "/markets/AAPL", "/activity", "/settings", "/signin", "/signup"]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert b"root" in r.data
    assert client.get("/api/v2/nope").status_code == 404
    assert client.get("/api/v2/nope").is_json
    assert client.get("/api").status_code == 404
    assert client.get("/static/app/missing.js").status_code == 404


def test_security_headers(client):
    r = client.get("/healthz")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]


BASE = {
    "BIGBUCKS_ENV": "production",
    "APP_ENV": "production",
    "SECRET_KEY": "s" * 40,
    "DATABASE_URL": "sqlite://",
    "SESSION_COOKIE_SECURE": True,
    "MAIL_BACKEND": "disabled",
    "AUTO_MIGRATE": False,
}


def _start(cfg):
    app = create_app(cfg)
    app.extensions["bigbucks_engine"].dispose()


@pytest.mark.parametrize("provider", ["fixture", "yahoo_dev", ""])
def test_production_refuses_dev_providers(provider):
    with pytest.raises(ConfigurationError):
        create_app({**BASE, "MARKET_DATA_PROVIDER": provider})


def test_production_requires_secure_config():
    cfg = {**BASE, "MARKET_DATA_PROVIDER": "twelvedata", "TWELVE_DATA_API_KEY": "k"}
    _start(cfg)
    for override in (
        {"SECRET_KEY": "short"},
        {"DATABASE_URL": None},
        {"SESSION_COOKIE_SECURE": False},
        {"MAIL_BACKEND": "console"},
        {"TWELVE_DATA_API_KEY": ""},
    ):
        with pytest.raises(ConfigurationError):
            _start({**cfg, **override})
