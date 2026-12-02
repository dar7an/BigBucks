"""Environment-based settings. No secrets belong in this file."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

LICENSED_PROVIDERS = frozenset({"twelvedata", "alphavantage"})
DEV_ONLY_PROVIDERS = frozenset({"yahoo_dev", "fixture"})
MAIL_BACKENDS = frozenset({"smtp", "console", "disabled"})


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _bool(name: str, default: str = "0") -> bool:
    return _env(name, default).lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: str) -> int:
    raw = _env(name, default)
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}.") from exc


def normalize_database_url(url: str) -> str:
    """Accept common Postgres URL spellings and pin the psycopg 3 driver."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


APP_ENV = _env("BIGBUCKS_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"


class Config:
    APP_ENV = APP_ENV
    SECRET_KEY = _env("SECRET_KEY")
    DATABASE_URL = _env("DATABASE_URL")
    AUTO_MIGRATE = _bool("AUTO_MIGRATE", "0" if IS_PRODUCTION else "1")

    MARKET_DATA_PROVIDER = _env(
        "MARKET_DATA_PROVIDER", "" if IS_PRODUCTION else "yahoo_dev"
    ).lower()
    TWELVE_DATA_API_KEY = _env("TWELVE_DATA_API_KEY")
    ALPHA_VANTAGE_API_KEY = _env("ALPHA_VANTAGE_API_KEY")
    MARKET_DATA_TIMEOUT_SECONDS = float(_env("MARKET_DATA_TIMEOUT_SECONDS", "4"))
    QUOTE_TTL_SECONDS = _int("QUOTE_TTL_SECONDS", "90")
    BARS_TTL_SECONDS = _int("BARS_TTL_SECONDS", str(6 * 60 * 60))

    DEFAULT_STARTING_CASH_CENTS = _int("DEFAULT_STARTING_CASH_CENTS", "10000000")

    MAIL_BACKEND = _env("MAIL_BACKEND", "disabled" if IS_PRODUCTION else "console").lower()
    MAIL_FROM = _env("MAIL_FROM")
    SMTP_HOST = _env("SMTP_HOST")
    SMTP_PORT = _int("SMTP_PORT", "587")
    SMTP_USERNAME = _env("SMTP_USERNAME")
    SMTP_PASSWORD = _env("SMTP_PASSWORD")
    SMTP_STARTTLS = _bool("SMTP_STARTTLS", "1")
    PUBLIC_BASE_URL = _env("PUBLIC_BASE_URL").rstrip("/")
    PASSWORD_RESET_TTL_MINUTES = _int("PASSWORD_RESET_TTL_MINUTES", "30")

    TRUST_PROXY_HOPS = _int("TRUST_PROXY_HOPS", "0")
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_NAME = "bigbucks_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", "1" if IS_PRODUCTION else "0")
    PERMANENT_SESSION_LIFETIME = timedelta(days=_int("SESSION_LIFETIME_DAYS", "30"))
    MAX_CONTENT_LENGTH = 64 * 1024
