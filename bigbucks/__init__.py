"""Flask application factory."""

from __future__ import annotations

import base64
import json
import logging
import re
import secrets
from pathlib import Path
from typing import Any

from flask import Flask, abort, g, jsonify, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy.engine import make_url
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import DEV_ONLY_PROVIDERS, MAIL_BACKENDS, PRODUCTION_PROVIDERS, normalize_database_url

csrf = CSRFProtect()
log = logging.getLogger(__name__)

# Client-side routes owned by the SPA; anything else under these prefixes is never the SPA.
_NON_SPA_PREFIXES = ("api/", "static/")
_NON_SPA_PATHS = {"api", "static", "healthz", "readyz"}
# Must match html.cspNonce in frontend/vite.config.ts; replacement happens before user data exists.
_CSP_NONCE_PLACEHOLDER = "BIGBUCKS_CSP_NONCE_PLACEHOLDER"
_SECURITY_REPORTS_PATH = "/api/v2/security-reports"
_SECURITY_REPORT_MAX_BYTES = 64 * 1024
_SECURITY_REPORT_TYPE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_REPORTING_ENDPOINTS = f'main-endpoint="{_SECURITY_REPORTS_PATH}"'


class ConfigurationError(RuntimeError):
    pass


def _validate_config(app: Flask) -> None:
    production = app.config["APP_ENV"] == "production"
    if app.config["APP_ENV"] not in {"development", "test", "production"}:
        raise ConfigurationError(
            f"BIGBUCKS_ENV must be development, test, or production; got {app.config['APP_ENV']!r}."
        )

    database = str(app.config.get("DATABASE_URL") or "")
    database_backend = None
    if database:
        try:
            database_backend = make_url(normalize_database_url(database)).get_backend_name()
        except Exception as exc:
            raise ConfigurationError(
                "DATABASE_URL is not a valid SQLAlchemy database URL."
            ) from exc
        if database_backend not in {"sqlite", "postgresql"}:
            raise ConfigurationError("DATABASE_URL must use SQLite (development) or Postgres.")
        if database_backend == "postgresql":
            driver = make_url(normalize_database_url(database)).drivername
            if driver != "postgresql+psycopg":
                raise ConfigurationError("Postgres DATABASE_URL must use the psycopg 3 driver.")

    numeric_settings = (
        ("MARKET_DATA_TIMEOUT_SECONDS", float(app.config["MARKET_DATA_TIMEOUT_SECONDS"])),
        ("QUOTE_TTL_SECONDS", int(app.config["QUOTE_TTL_SECONDS"])),
        ("BARS_TTL_SECONDS", int(app.config["BARS_TTL_SECONDS"])),
        ("SEARCH_TTL_SECONDS", int(app.config["SEARCH_TTL_SECONDS"])),
        ("ORDER_QUOTE_MAX_OPEN_AGE_SECONDS", int(app.config["ORDER_QUOTE_MAX_OPEN_AGE_SECONDS"])),
        (
            "ORDER_QUOTE_MAX_CLOSED_AGE_SECONDS",
            int(app.config["ORDER_QUOTE_MAX_CLOSED_AGE_SECONDS"]),
        ),
        ("PASSWORD_RESET_TTL_MINUTES", int(app.config["PASSWORD_RESET_TTL_MINUTES"])),
        ("SESSION_LIFETIME_DAYS", app.config["PERMANENT_SESSION_LIFETIME"].days),
        ("RATE_LIMIT_REGISTRATION_PER_IP", int(app.config["RATE_LIMIT_REGISTRATION_PER_IP"])),
        (
            "RATE_LIMIT_REGISTRATION_WINDOW_SECONDS",
            int(app.config["RATE_LIMIT_REGISTRATION_WINDOW_SECONDS"]),
        ),
        ("RATE_LIMIT_SEARCH_PER_USER", int(app.config["RATE_LIMIT_SEARCH_PER_USER"])),
        ("RATE_LIMIT_SEARCH_PER_IP", int(app.config["RATE_LIMIT_SEARCH_PER_IP"])),
        ("RATE_LIMIT_MARKET_PER_USER", int(app.config["RATE_LIMIT_MARKET_PER_USER"])),
        ("RATE_LIMIT_MARKET_PER_IP", int(app.config["RATE_LIMIT_MARKET_PER_IP"])),
        ("RATE_LIMIT_ORDER_PER_USER", int(app.config["RATE_LIMIT_ORDER_PER_USER"])),
        ("RATE_LIMIT_ORDER_PER_IP", int(app.config["RATE_LIMIT_ORDER_PER_IP"])),
        ("RATE_LIMIT_EXPORT_PER_USER", int(app.config["RATE_LIMIT_EXPORT_PER_USER"])),
        ("RATE_LIMIT_EXPORT_PER_IP", int(app.config["RATE_LIMIT_EXPORT_PER_IP"])),
        ("RATE_LIMIT_RESET_EMAIL_IP", int(app.config["RATE_LIMIT_RESET_EMAIL_IP"])),
        ("RATE_LIMIT_RESET_EMAIL", int(app.config["RATE_LIMIT_RESET_EMAIL"])),
        ("RATE_LIMIT_RESET_IP", int(app.config["RATE_LIMIT_RESET_IP"])),
        ("EXPORT_MAX_ENTRIES", int(app.config["EXPORT_MAX_ENTRIES"])),
    )
    invalid_numeric = [name for name, value in numeric_settings if value <= 0]
    if invalid_numeric:
        raise ConfigurationError(
            "These settings must be positive: " + ", ".join(invalid_numeric) + "."
        )
    if not 1 <= int(app.config["SMTP_PORT"]) <= 65535:
        raise ConfigurationError("SMTP_PORT must be between 1 and 65535.")
    if int(app.config["TRUST_PROXY_HOPS"]) < 0:
        raise ConfigurationError("TRUST_PROXY_HOPS cannot be negative.")

    provider = str(app.config.get("MARKET_DATA_PROVIDER") or "")
    known = PRODUCTION_PROVIDERS | DEV_ONLY_PROVIDERS
    if provider not in known:
        raise ConfigurationError(
            f"MARKET_DATA_PROVIDER must be one of {sorted(known)}; got {provider!r}. "
            "Production currently supports only twelvedata."
        )
    if app.config.get("MAIL_BACKEND") not in MAIL_BACKENDS:
        raise ConfigurationError(f"MAIL_BACKEND must be one of {sorted(MAIL_BACKENDS)}.")
    if provider == "twelvedata" and not app.config.get("TWELVE_DATA_API_KEY"):
        raise ConfigurationError("MARKET_DATA_PROVIDER=twelvedata requires TWELVE_DATA_API_KEY.")
    if provider == "alphavantage" and not app.config.get("ALPHA_VANTAGE_API_KEY"):
        raise ConfigurationError(
            "MARKET_DATA_PROVIDER=alphavantage requires ALPHA_VANTAGE_API_KEY."
        )
    if provider == "yahoo_dev" and not app.config.get("YAHOO_DEV_ACKNOWLEDGE_TERMS"):
        raise ConfigurationError(
            "MARKET_DATA_PROVIDER=yahoo_dev requires YAHOO_DEV_ACKNOWLEDGE_TERMS=1. "
            "Yahoo prohibits automated access or collection for any purpose without express "
            "prior permission; local/non-commercial use is not an exemption."
        )
    if not production:
        return
    problems = []
    if len(str(app.config.get("SECRET_KEY") or "")) < 32:
        problems.append("SECRET_KEY must be set to at least 32 random characters")
    if not database:
        problems.append("DATABASE_URL must point at the production database (Postgres)")
    elif database_backend != "postgresql":
        problems.append("DATABASE_URL must use Postgres in production; SQLite is development-only")
    if provider in DEV_ONLY_PROVIDERS:
        problems.append(
            f"MARKET_DATA_PROVIDER={provider} is not production-eligible; configure twelvedata"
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
    elif app.config.get("MAIL_BACKEND") == "smtp" and not str(
        app.config.get("PUBLIC_BASE_URL")
    ).startswith("https://"):
        problems.append("PUBLIC_BASE_URL must use https in production")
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


def _configure_logging() -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        )
    # Alembic plugin registration messages are noisy on every process/probe and
    # add no operational signal; migration upgrade messages remain visible.
    logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    _configure_logging()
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
    _register_security_reports(app)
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
        except Exception as exc:
            # Do not copy driver exception text into logs: it can contain connection details.
            log.warning("readiness check failed with %s", type(exc).__name__)
            return jsonify({"status": "unavailable", "database": "unreachable"}), 503
        if current != head:
            return jsonify(
                {"status": "unavailable", "database": "migrations pending", "current": current}
            ), 503
        return jsonify({"status": "ready", "migration": current})


def _register_security_reports(app: Flask) -> None:
    @app.post(_SECURITY_REPORTS_PATH)
    def security_reports():
        raw = request.get_data(cache=True)
        if len(raw) > _SECURITY_REPORT_MAX_BYTES:
            return jsonify(
                {
                    "error": "Security report batch is too large.",
                    "code": "invalid_security_report",
                }
            ), 413
        try:
            payload = json.loads(raw)
        except ValueError:
            return jsonify(
                {
                    "error": "Security report body must be valid JSON.",
                    "code": "invalid_security_report",
                }
            ), 400

        report_types: list[str] = []
        if isinstance(payload, list) and payload:
            for item in payload:
                if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                    return jsonify(
                        {
                            "error": "Security report entries must have a report type.",
                            "code": "invalid_security_report",
                        }
                    ), 400
                if not _SECURITY_REPORT_TYPE_RE.fullmatch(item["type"]):
                    return jsonify(
                        {
                            "error": "Security report type is invalid.",
                            "code": "invalid_security_report",
                        }
                    ), 400
                report_types.append(item["type"])
        elif isinstance(payload, dict) and isinstance(payload.get("csp-report"), dict):
            report_types.append("csp-violation")
        else:
            return jsonify(
                {
                    "error": "Security report must use the Reporting API or CSP report shape.",
                    "code": "invalid_security_report",
                }
            ), 400

        log.info(
            "security report batch accepted: count=%d types=%s",
            len(report_types),
            ",".join(sorted(set(report_types))),
        )
        return "", 204

    csrf.exempt(security_reports)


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
        shell = index.read_bytes()
        placeholder = _CSP_NONCE_PLACEHOLDER.encode("ascii")
        if placeholder not in shell:
            log.error("SPA shell is missing its CSP nonce placeholder; rebuild the frontend")
            return (
                "The web client build is stale. Run `npm run build` in frontend/.",
                500,
                {"Content-Type": "text/plain; charset=utf-8"},
            )
        nonce = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        g.csp_nonce = nonce
        return (
            shell.replace(placeholder, nonce.encode("ascii")),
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


def _csp_policy(nonce: str | None) -> str:
    if nonce is None:
        script_src = "script-src 'none'"
        style_src = "style-src 'self'"
        style_src_elem = "style-src-elem 'self'"
    else:
        script_src = f"script-src 'nonce-{nonce}' 'strict-dynamic' 'report-sample'"
        style_src = f"style-src 'self' 'nonce-{nonce}'"
        style_src_elem = f"style-src-elem 'self' 'nonce-{nonce}'"
    return "; ".join(
        [
            "default-src 'self'",
            script_src,
            style_src,
            style_src_elem,
            "style-src-attr 'unsafe-inline'",
            "img-src 'self' data:",
            "font-src 'self' data:",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
            "report-to main-endpoint",
        ]
    )


def _register_headers(app: Flask) -> None:
    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
        )
        response.headers.setdefault("Reporting-Endpoints", _REPORTING_ENDPOINTS)
        nonce = getattr(g, "csp_nonce", None)
        response.headers.setdefault("Content-Security-Policy", _csp_policy(nonce))
        response.headers.setdefault(
            "Content-Security-Policy-Report-Only",
            "; ".join(
                [
                    "require-trusted-types-for 'script'",
                    "trusted-types 'none'",
                    "report-to main-endpoint",
                ]
            ),
        )
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif request.path.startswith("/static/app/assets/") and re.search(
            r"[-_][A-Za-z0-9_-]{8,}\.(js|css|woff2?|png|svg|webp|avif)$", request.path
        ):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response
