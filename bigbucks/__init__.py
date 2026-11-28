"""Flask application factory."""

from __future__ import annotations

import contextlib
import secrets
from pathlib import Path

from flask import Flask, flash, g, jsonify, redirect, render_template, request, send_file, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect

from . import formatters

csrf = CSRFProtect()
_DEFAULT_SECRET_KEY = "dev-change-me"


def _load_or_create_secret_key(app: Flask) -> None:
    """Keep local setup zero-config without shipping a known signing key."""
    configured = str(app.config.get("SECRET_KEY") or "")
    if configured != _DEFAULT_SECRET_KEY:
        return
    if app.config.get("APP_ENV") == "production":
        raise RuntimeError(
            "SECRET_KEY must be set when BIGBUCKS_ENV=production. "
            "Generate one with: python -c 'import secrets; print(secrets.token_hex(32))'"
        )
    key_path = Path(app.instance_path) / "secret_key"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if not key_path.exists():
        key_path.write_text(secrets.token_hex(32), encoding="utf-8")
        with contextlib.suppress(OSError):
            key_path.chmod(0o600)
    app.config["SECRET_KEY"] = key_path.read_text(encoding="utf-8").strip()


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    db_folder = Path(app.root_path) / "database"
    db_folder.mkdir(parents=True, exist_ok=True)
    app.config.from_object("bigbucks.config.Config")
    app.config["DATABASE"] = app.config.get("DATABASE") or str(db_folder / "stock_database.db")
    if test_config:
        app.config.update(test_config)
    _load_or_create_secret_key(app)

    csrf.init_app(app)

    from . import db as db_module

    db_module.init_app(app)

    from . import account, admin, api, auth, history, home, metrics, search, trade

    app.register_blueprint(auth.bp)
    app.register_blueprint(home.bp)
    app.register_blueprint(search.bp)
    app.register_blueprint(trade.bp)
    app.register_blueprint(account.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(metrics.bp)
    app.register_blueprint(history.bp)
    app.register_blueprint(api.bp)

    app.add_url_rule("/", endpoint="index", view_func=home.index)

    @app.route("/app")
    @app.route("/app/")
    @app.route("/app/<path:_path>")
    def react_app(_path: str = ""):
        index = Path(app.static_folder or "") / "app" / "index.html"
        if index.exists():
            return send_file(index)
        return (
            "The Astryx interface has not been built. Run `npm run build` in frontend/.",
            503,
            {"Content-Type": "text/plain; charset=utf-8"},
        )

    @app.before_request
    def prepare_request() -> None:
        g.csp_nonce = secrets.token_urlsafe(16)

    app.before_request(auth.load_logged_in_user)

    for name, func in {
        "usd": formatters.usd,
        "signed_usd": formatters.signed_usd,
        "pct": formatters.pct,
        "signed_pct": formatters.signed_pct,
        "compact": formatters.compact_number,
        "shares": formatters.shares,
    }.items():
        app.jinja_env.filters[name] = func

    @app.context_processor
    def inject_globals():
        return {
            "paper_disclaimer": (
                "Paper trading — virtual cash, last close, whole shares, no commissions."
            )
        }

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(500)
    def server_error(_e):
        return render_template("errors/500.html"), 500

    @app.errorhandler(CSRFError)
    def csrf_error(_e):
        message = "This form expired. Refresh the page and try again."
        if request.path.startswith("/api/v1/"):
            return jsonify({"error": message}), 400
        flash(message, "error")
        target = request.referrer or ""
        if auth.is_safe_redirect_target(target, request.host):
            return redirect(target)
        return redirect(url_for("auth.login"))

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
        )
        nonce = getattr(g, "csp_nonce", "")
        script_src = "'self'" + (f" 'nonce-{nonce}'" if nonce else "")
        response.headers.setdefault(
            "Content-Security-Policy",
            "; ".join(
                [
                    "default-src 'self'",
                    f"script-src {script_src}",
                    "style-src 'self' 'unsafe-inline'",
                    "img-src 'self' data:",
                    "font-src 'self'",
                    "connect-src 'self'",
                    "object-src 'none'",
                    "base-uri 'self'",
                    "form-action 'self'",
                    "frame-ancestors 'self'",
                ]
            ),
        )
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    return app
