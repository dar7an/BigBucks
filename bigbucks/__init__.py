"""Flask application factory."""

from __future__ import annotations

import logging
import secrets
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import DEV_ONLY_PROVIDERS, LICENSED_PROVIDERS, MAIL_BACKENDS

csrf = CSRFProtect()
log = logging.getLogger(__name__)

# Client-side routes owned by the SPA; anything else under these prefixes is never the SPA.
_NON_SPA_PREFIXES = ("api/", "static/")
_NON_SPA_PATHS = {"api", "static", "healthz", "readyz"}


class ConfigurationError(RuntimeError):
    pass


def _validate_config(app: Flask) -> None:
    production = app.config["APP_ENV"] == "production"
    provider = str(app.config.get("MARKET_DATA_PROVIDER") or "")
    known = LICENSED_PROVIDERS | DEV_ONLY_PROVIDERS
    if provider not in known:
        raise ConfigurationError(
            f"MARKET_DATA_PROVIDER must be one of {sorted(known)}; got {provider!r}. "
            "Production requires a licensed provider: twelvedata or alphavantage."
        )
    if app.config.get("MAIL_BACKEND") not in MAIL_BACKENDS:
        raise ConfigurationError(f"MAIL_BACKEND must be one of {sorted(MAIL_BACKENDS)}.")
    if provider == "twelvedata" and not app.config.get("TWELVE_DATA_API_KEY"):
        raise ConfigurationError("MARKET_DATA_PROVIDER=twelvedata requires TWELVE_DATA_API_KEY.")
    if provider == "alphavantage" and not app.config.get("ALPHA_VANTAGE_API_KEY"):
        raise ConfigurationError(
            "MARKET_DATA_PROVIDER=alphavantage requires ALPHA_VANTAGE_API_KEY."
        )
    if not production:
        return
    problems = []
    if len(str(app.config.get("SECRET_KEY") or "")) < 32:
        problems.append("SECRET_KEY must be set to at least 32 random characters")
    if not app.config.get("DATABASE_URL"):
        problems.append("DATABASE_URL must point at the production database (Postgres)")
    if provider in DEV_ONLY_PROVIDERS:
        problems.append(
            f"MARKET_DATA_PROVIDER={provider} is development-only; configure a licensed provider"
        )
    if not app.config.get("SESSION_COOKIE_SECURE"):
        problems.append("SESSION_COOKIE_SECURE must be enabled")
    if app.config.get("MAIL_BACKEND") == "console":
        problems.append("MAIL_BACKEND=console is development-only; use smtp or disabled")
    if app.config.get("MAIL_BACKEND") == "smtp" and not (
        app.config.get("SMTP_HOST") and app.config.get("MAIL_FROM")
    ):
        problems.append("MAIL_BACKEND=smtp requires SMTP_HOST and MAIL_FROM")
    if app.config.get("MAIL_BACKEND") == "smtp" and not app.config.get("PUBLIC_BASE_URL"):
        problems.append("MAIL_BACKEND=smtp requires PUBLIC_BASE_URL for reset links")
    if problems:
        raise ConfigurationError("Refusing to start in production: " + "; ".join(problems) + ".")


def _ensure_secret_key(app: Flask) -> None:
    """Zero-config local setup without shipping a known signing key."""
    if app.config.get("SECRET_KEY") or app.config["APP_ENV"] == "production":
        return
    key_path = Path(app.instance_path) / "secret_key"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if not key_path.exists():
        key_path.write_text(secrets.token_hex(32), encoding="utf-8")
        key_path.chmod(0o600)
    app.config["SECRET_KEY"] = key_path.read_text(encoding="utf-8").strip()


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object("bigbucks.config.Config")
    if test_config:
        app.config.update(test_config)
    _ensure_secret_key(app)
    _validate_config(app)

    hops = int(app.config.get("TRUST_PROXY_HOPS") or 0)
    if hops > 0:
        app.wsgi_app = ProxyFix(  # type: ignore[method-assign]
            app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops
        )

    csrf.init_app(app)

    from . import auth, db, market
    from .api import bp as api_bp

    db.init_app(app)
    market.init_app(app)
    app.register_blueprint(api_bp)
    app.before_request(auth.load_current_user)

    _register_health(app)
    _register_spa(app)
    _register_errors(app)
    _register_headers(app)
    return app


def _register_health(app: Flask) -> None:
    from . import db

    @app.get("/healthz")
    def healthz():
        return jsonify({"status": "ok"})

    @app.get("/readyz")
    def readyz():
        try:
            db.ping()
            current, head = db.migration_status(app)
        except Exception:
            log.exception("readiness check failed")
            return jsonify({"status": "unavailable", "database": "unreachable"}), 503
        if current != head:
            return jsonify(
                {"status": "unavailable", "database": "migrations pending", "current": current}
            ), 503
        return jsonify({"status": "ready", "migration": current})


def _register_spa(app: Flask) -> None:
    def spa_index() -> Path:
        return Path(app.static_folder or "") / "app" / "index.html"

    @app.get("/")
    @app.get("/<path:path>")
    def spa(path: str = ""):
        if path in _NON_SPA_PATHS or path.startswith(_NON_SPA_PREFIXES):
            abort(404)
        index = spa_index()
        if not index.exists():
            return (
                "The web client has not been built. Run `npm ci && npm run build` in frontend/.",
                503,
                {"Content-Type": "text/plain; charset=utf-8"},
            )
        return (
            index.read_bytes(),
            200,
            {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"},
        )


def _wants_json() -> bool:
    return request.path.startswith("/api/") or request.path in {"/healthz", "/readyz"}


def _register_errors(app: Flask) -> None:
    @app.errorhandler(CSRFError)
    def csrf_error(_e: CSRFError):
        return jsonify(
            {"error": "Your session expired. Refresh and try again.", "code": "csrf_failed"}
        ), 400

    @app.errorhandler(HTTPException)
    def http_error(e: HTTPException):
        if not _wants_json():
            return e
        code = (e.name or "error").lower().replace(" ", "_")
        return jsonify({"error": e.description or e.name, "code": code}), e.code or 500

    @app.errorhandler(Exception)
    def server_error(e: Exception):
        log.exception("unhandled error")
        if _wants_json():
            return jsonify({"error": "Something went wrong.", "code": "server_error"}), 500
        return "Internal Server Error", 500


def _register_headers(app: Flask) -> None:
    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "; ".join(
                [
                    "default-src 'self'",
                    "script-src 'self'",
                    "style-src 'self' 'unsafe-inline'",
                    "img-src 'self' data:",
                    "font-src 'self' data:",
                    "connect-src 'self'",
                    "object-src 'none'",
                    "base-uri 'self'",
                    "form-action 'self'",
                    "frame-ancestors 'none'",
                ]
            ),
        )
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response
