"""Shared input validation."""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-^=]{0,14}$")
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 256
MAX_EMAIL_LENGTH = 254
MAX_DISPLAY_NAME_LENGTH = 80


def normalize_email(raw: object) -> str:
    return str(raw or "").strip().lower()


def valid_email(email: str) -> bool:
    has_controls = any(ord(ch) < 32 or ord(ch) == 127 for ch in email)
    return (
        len(email) <= MAX_EMAIL_LENGTH
        and not has_controls
        and EMAIL_RE.fullmatch(email) is not None
    )


def normalize_ticker(raw: object) -> str:
    return str(raw or "").strip().upper()


def valid_ticker(ticker: str) -> bool:
    return TICKER_RE.fullmatch(ticker) is not None


def password_error(password: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Choose a password with at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Choose a password with at most {MAX_PASSWORD_LENGTH} characters."
    return None


def display_name_error(name: str) -> str | None:
    if len(name) > MAX_DISPLAY_NAME_LENGTH:
        return f"Display names must be at most {MAX_DISPLAY_NAME_LENGTH} characters."
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return "Display names cannot contain control characters."
    return None
