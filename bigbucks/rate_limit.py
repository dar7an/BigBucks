"""Database-backed fixed-window rate limits shared across workers."""

from __future__ import annotations

from datetime import timedelta

from flask import jsonify
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .db import get_session, require_clean_session
from .models import RateLimit, utcnow


def consume_fixed_window(key: str, limit: int, window: timedelta) -> int:
    """Consume one hit and return the Retry-After seconds, or zero when allowed."""
    for attempt in range(2):
        db = get_session()
        require_clean_session(db, "consume_fixed_window")
        now = utcnow()
        row = db.scalar(select(RateLimit).where(RateLimit.key == key).with_for_update())
        inserted = False
        if row is None:
            row = RateLimit(key=key, failures=0, window_started_at=now)
            db.add(row)
            inserted = True
        elif now - row.window_started_at >= window:
            row.failures = 0
            row.window_started_at = now
            row.locked_until = None
        row.failures += 1
        elapsed = now - row.window_started_at
        retry = max(1, int((window - elapsed).total_seconds())) if row.failures > limit else 0
        try:
            db.commit()
            return retry
        except IntegrityError:
            db.rollback()
            if inserted and attempt == 0:
                continue
            raise
    raise RuntimeError("unreachable")


def rate_limit_response(retry_after: int):
    response = jsonify(
        {
            "error": f"Too many requests. Try again in {retry_after} seconds.",
            "code": "rate_limited",
            "retry_after_seconds": retry_after,
        }
    )
    response.status_code = 429
    response.headers["Retry-After"] = str(retry_after)
    return response
