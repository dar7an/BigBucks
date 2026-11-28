"""Environment-based settings. No secrets belong in this file."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: str) -> float:
    raw = os.environ.get(name, default)
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}.") from exc


class Config:
    APP_ENV = os.environ.get("BIGBUCKS_ENV", "development").strip().lower()
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-change-me")
    ALPHA_VANTAGE_API_KEY = os.environ.get("ALPHA_VANTAGE_API_KEY", "").strip()
    MARKET_DATA_SOURCE = os.environ.get("MARKET_DATA_SOURCE", "fixture").strip().lower()
    RISK_FREE_RATE = _float("RISK_FREE_RATE", "0.043")
    STARTING_CASH = _float("STARTING_CASH", "1000000")
    SEED_DEMO_USERS = _bool("SEED_DEMO_USERS", "1")
    METRICS_LOOKBACK_DAYS = 365
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 8 * 60 * 60
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", "1" if APP_ENV == "production" else "0")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    MAX_CONTENT_LENGTH = 64 * 1024
    DATABASE = os.environ.get("BIGBUCKS_DATABASE", "").strip()
