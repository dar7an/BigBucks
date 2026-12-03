import pytest

from bigbucks import ConfigurationError, create_app


def test_health_and_ready(client):
    assert client.get("/healthz").json == {"status": "ok"}
    r = client.get("/readyz")
    assert r.status_code == 200 and r.json["status"] == "ready"


def test_spa_routes_and_exclusions(app, client, tmp_path, monkeypatch):
    index = tmp_path / "static" / "app" / "index.html"
    index.parent.mkdir(parents=True)
    index.write_text(
        "<div id=root></div>"
        '<meta property="csp-nonce" nonce="BIGBUCKS_CSP_NONCE_PLACEHOLDER">'
        '<script type="module" src="/static/app/assets/index.js" '
        'nonce="BIGBUCKS_CSP_NONCE_PLACEHOLDER"></script>'
    )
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
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "base-uri 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "report-to main-endpoint" in csp
    assert r.headers["Reporting-Endpoints"] == 'main-endpoint="/api/v2/security-reports"'
    report_only = r.headers["Content-Security-Policy-Report-Only"]
    assert "require-trusted-types-for 'script'" in report_only
    assert "trusted-types 'none'" in report_only
    assert "report-to main-endpoint" in report_only


def test_spa_shell_script_nonce_matches_csp(app, client, tmp_path, monkeypatch):
    import re

    index = tmp_path / "static" / "app" / "index.html"
    index.parent.mkdir(parents=True)
    index.write_text(
        "<!doctype html>"
        '<meta property="csp-nonce" nonce="BIGBUCKS_CSP_NONCE_PLACEHOLDER">'
        '<script type="module" crossorigin src="/static/app/assets/index.js" '
        'nonce="BIGBUCKS_CSP_NONCE_PLACEHOLDER"></script>'
        '<link rel="stylesheet" crossorigin href="/static/app/assets/index.css" '
        'nonce="BIGBUCKS_CSP_NONCE_PLACEHOLDER">'
    )
    monkeypatch.setattr(app, "static_folder", str(tmp_path / "static"))

    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "BIGBUCKS_CSP_NONCE_PLACEHOLDER" not in html
    script_nonce = re.search(r'<script[^>]+nonce="([^"]+)"', html)
    meta_nonce = re.search(r'<meta property="csp-nonce" nonce="([^"]+)"', html)
    style_nonce = re.search(r'<link[^>]+nonce="([^"]+)"', html)
    assert script_nonce and meta_nonce and style_nonce
    nonce = script_nonce.group(1)
    assert meta_nonce.group(1) == nonce
    assert style_nonce.group(1) == nonce

    csp = response.headers["Content-Security-Policy"]
    assert f"script-src 'nonce-{nonce}' 'strict-dynamic' 'report-sample'" in csp
    assert f"style-src 'self' 'nonce-{nonce}'" in csp
    assert f"style-src-elem 'self' 'nonce-{nonce}'" in csp
    assert "style-src-attr 'unsafe-inline'" in csp
    assert "base-uri 'none'" in csp

    second = client.get("/")
    second_nonce = re.search(r'<script[^>]+nonce="([^"]+)"', second.get_data(as_text=True))
    assert second_nonce and second_nonce.group(1) != nonce


def test_security_report_endpoint(client, caplog):
    import logging

    client.application.config["WTF_CSRF_ENABLED"] = True
    caplog.set_level(logging.INFO, logger="bigbucks")
    payload = [
        {
            "type": "csp-violation",
            "url": "http://localhost/?secret=do-not-log",
            "body": {"effectiveDirective": "script-src", "blockedURL": "inline"},
        }
    ]
    response = client.post(
        "/api/v2/security-reports",
        json=payload,
        content_type="application/reports+json",
    )
    assert response.status_code == 204
    assert response.headers["Cache-Control"] == "no-store"
    assert "security report batch accepted: count=1 types=csp-violation" in caplog.text
    assert "do-not-log" not in caplog.text

    legacy = client.post(
        "/api/v2/security-reports",
        json={"csp-report": {"effective-directive": "script-src"}},
        content_type="application/csp-report",
    )
    assert legacy.status_code == 204
    invalid = client.post("/api/v2/security-reports", data="not json", content_type="text/plain")
    assert invalid.status_code == 400
    assert invalid.json["code"] == "invalid_security_report"

    malicious_type = client.post(
        "/api/v2/security-reports",
        json=[{"type": "csp-violation\nforged-log-line"}],
        content_type="application/reports+json",
    )
    assert malicious_type.status_code == 400

    oversized = client.post(
        "/api/v2/security-reports",
        data=b" " * (64 * 1024 + 1),
        content_type="application/reports+json",
    )
    assert oversized.status_code == 413


def test_api_responses_remain_no_store(client):
    response = client.get("/api/v2/auth/me")
    assert response.headers["Cache-Control"] == "no-store"


BASE = {
    "BIGBUCKS_ENV": "production",
    "APP_ENV": "production",
    "SECRET_KEY": "s" * 40,
    "DATABASE_URL": "postgresql+psycopg://bigbucks:secret@db.example.internal/bigbucks",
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
        {"DATABASE_URL": "sqlite://"},
        {"DATABASE_URL": "sqlite:///x.db"},
        {"DATABASE_URL": "mysql+pymysql://u:p@db/bigbucks"},
        {"DATABASE_URL": "postgresql+psycopg2://u:p@db/bigbucks"},
        {"SESSION_COOKIE_SECURE": False},
        {"MAIL_BACKEND": "console"},
        {"TWELVE_DATA_API_KEY": ""},
    ):
        with pytest.raises(ConfigurationError):
            _start({**cfg, **override})


def test_production_smtp_reset_links_require_https():
    cfg = {
        **BASE,
        "MARKET_DATA_PROVIDER": "twelvedata",
        "TWELVE_DATA_API_KEY": "k",
        "MAIL_BACKEND": "smtp",
        "SMTP_HOST": "smtp.example.internal",
        "MAIL_FROM": "no-reply@example.com",
        "PUBLIC_BASE_URL": "https://bigbucks.example.com",
    }
    _start(cfg)
    with pytest.raises(ConfigurationError):
        _start({**cfg, "PUBLIC_BASE_URL": "http://bigbucks.example.com"})
