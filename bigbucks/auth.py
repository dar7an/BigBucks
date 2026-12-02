"""Email/password authentication, server-side sessions, throttling, and password reset."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from flask import current_app, g, request, session
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_session, require_clean_session
from .models import PasswordResetToken, RateLimit, User, UserSession, utcnow

MAX_LOGIN_FAILURES = 5
LOGIN_WINDOW = timedelta(minutes=15)
LOCK_DURATION = timedelta(minutes=15)
RESET_REQUESTS_PER_WINDOW = 3
SESSION_TOUCH_INTERVAL = timedelta(minutes=5)
_DUMMY_HASH = generate_password_hash("bigbucks-timing-equalizer")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(user: User | None, password: str) -> bool:
    """Constant-ish time: always run one hash check, even for unknown emails."""
    ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
    return ok and user is not None


def load_current_user() -> None:
    g.user = None
    g.session_record = None
    if request.endpoint in {"static", "healthz", "readyz"}:
        return
    raw = session.get("sid")
    if not isinstance(raw, str):
        return
    db = get_session()
    record = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash(raw)))
    now = utcnow()
    if record is None or record.expires_at <= now:
        session.pop("sid", None)
        return
    user = db.get(User, record.user_id)
    if user is None:
        session.pop("sid", None)
        return
    if now - record.last_seen_at > SESSION_TOUCH_INTERVAL:
        record.last_seen_at = now
        db.commit()
    g.user = user
    g.session_record = record


def start_session(user: User) -> None:
    """Rotate the Flask session (fixation defence) and record a new server-side session."""
    token = secrets.token_urlsafe(32)
    lifetime = current_app.permanent_session_lifetime
    db = get_session()
    require_clean_session(db, "start_session")
    db.add(
        UserSession(user_id=user.id, token_hash=token_hash(token), expires_at=utcnow() + lifetime)
    )
    user.last_login_at = utcnow()
    db.commit()
    session.clear()
    session["sid"] = token
    session.permanent = True


def end_session() -> None:
    raw = session.get("sid")
    if isinstance(raw, str):
        db = get_session()
        require_clean_session(db, "end_session")
        db.execute(delete(UserSession).where(UserSession.token_hash == token_hash(raw)))
        db.commit()
    session.clear()


def revoke_other_sessions(user_id: int, keep_hash: str | None) -> None:
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if keep_hash:
        stmt = stmt.where(UserSession.token_hash != keep_hash)
    get_session().execute(stmt)


def current_session_hash() -> str | None:
    record = getattr(g, "session_record", None)
    return record.token_hash if record else None


# --- throttling -----------------------------------------------------------------------------


def client_ip() -> str:
    return request.remote_addr or "unknown"


def email_throttle_id(email: str) -> str:
    """Keyed hash for email-derived throttle keys; plaintext emails are not retained."""
    secret = str(current_app.config["SECRET_KEY"]).encode()
    return hmac.new(secret, email.encode(), hashlib.sha256).hexdigest()


def lock_remaining(key: str) -> int:
    row = get_session().get(RateLimit, key)
    if row is None or row.locked_until is None:
        return 0
    return max(0, int((row.locked_until - utcnow()).total_seconds()))


def record_failure(
    key: str, limit: int = MAX_LOGIN_FAILURES, lock: timedelta = LOCK_DURATION
) -> None:
    """Atomically increment a throttling counter, including under concurrent failures."""
    for attempt in range(2):
        db = get_session()
        require_clean_session(db, "record_failure")
        now = utcnow()
        row = db.scalar(select(RateLimit).where(RateLimit.key == key).with_for_update())
        inserted = False
        if row is None or now - row.window_started_at > LOGIN_WINDOW:
            if row is None:
                row = RateLimit(key=key, failures=0, window_started_at=now)
                db.add(row)
                inserted = True
            row.failures = 0
            row.window_started_at = now
            row.locked_until = None
        row.failures += 1
        if row.failures >= limit:
            row.locked_until = now + lock
            row.failures = 0
            row.window_started_at = now
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            if inserted and attempt == 0:
                continue
            raise


def clear_failures(key: str) -> None:
    db = get_session()
    require_clean_session(db, "clear_failures")
    db.execute(delete(RateLimit).where(RateLimit.key == key))
    db.commit()


# --- password reset -------------------------------------------------------------------------


def create_reset_token(user: User) -> str:
    db = get_session()
    require_clean_session(db, "create_reset_token")
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)
        )
    )
    token = secrets.token_urlsafe(32)
    ttl = timedelta(minutes=int(current_app.config["PASSWORD_RESET_TTL_MINUTES"]))
    db.add(
        PasswordResetToken(user_id=user.id, token_hash=token_hash(token), expires_at=utcnow() + ttl)
    )
    db.commit()
    return token


def consume_reset_token(token: str, new_password: str) -> User | None:
    db = get_session()
    require_clean_session(db, "consume_reset_token")
    record = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash(token))
        .with_for_update()
    )
    now: datetime = utcnow()
    if record is None or record.used_at is not None or record.expires_at <= now:
        db.rollback()
        return None
    user = db.get(User, record.user_id)
    if user is None:
        db.rollback()
        return None
    record.used_at = now
    user.password_hash = hash_password(new_password)
    revoke_other_sessions(user.id, None)
    db.commit()
    return user
