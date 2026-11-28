"""Shared input validation for form and market-data boundaries."""

from __future__ import annotations

import re

USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,31}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256
MAX_EMAIL_LENGTH = 254
MAX_NAME_LENGTH = 80
MAX_TRADE_QUANTITY = 1_000_000


def valid_email(email: str) -> bool:
    return len(email) <= MAX_EMAIL_LENGTH and EMAIL_RE.fullmatch(email) is not None


def valid_ticker(ticker: str) -> bool:
    return TICKER_RE.fullmatch(ticker) is not None


def password_error(password: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Choose a password with at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Choose a password with at most {MAX_PASSWORD_LENGTH} characters."
    return None


def parse_share_quantity(raw: str) -> int | None:
    """Parse a positive ASCII decimal quantity; reject Unicode digits and huge orders."""
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    quantity = int(raw)
    if quantity < 1 or quantity > MAX_TRADE_QUANTITY:
        return None
    return quantity
