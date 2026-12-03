from __future__ import annotations

from datetime import timedelta

from flask import current_app, g, jsonify
from flask_wtf.csrf import generate_csrf
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import auth, mailer
from ..db import get_session
from ..ledger import deposit
from ..models import User
from ..money import MAX_STARTING_CASH_CENTS, MIN_STARTING_CASH_CENTS
from ..rate_limit import consume_fixed_window
from ..validation import display_name_error, normalize_email, password_error, valid_email
from . import ApiError, bp, error, int_field, json_body


def user_json(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "starting_cash_cents": user.starting_cash_cents,
        "created_at": user.created_at.isoformat(),
    }


def validate_starting_cash(value: int) -> int:
    if not MIN_STARTING_CASH_CENTS <= value <= MAX_STARTING_CASH_CENTS:
        raise ApiError(
            f"Starting cash must be between ${MIN_STARTING_CASH_CENTS // 100:,} and "
            f"${MAX_STARTING_CASH_CENTS // 100:,}.",
            code="invalid_starting_cash",
            field="starting_cash_cents",
        )
    return value


def clean_display_name(raw: object) -> str | None:
    name = str(raw or "").strip()
    message = display_name_error(name)
    if message:
        raise ApiError(message, code="invalid_display_name", field="display_name")
    return name or None


@bp.get("/auth/me")
def me():
    return jsonify(
        {
            "user": user_json(g.user) if g.user else None,
            "csrf_token": generate_csrf(),
            "password_reset_available": mailer.enabled(),
        }
    )


@bp.post("/auth/register")
def register():
    retry = consume_fixed_window(
        f"register:ip:{auth.client_ip()}",
        int(current_app.config["RATE_LIMIT_REGISTRATION_PER_IP"]),
        timedelta(seconds=int(current_app.config["RATE_LIMIT_REGISTRATION_WINDOW_SECONDS"])),
    )
    if retry:
        return error(
            f"Too many registration attempts. Try again in {retry} seconds.",
            429,
            "rate_limited",
        )
    body = json_body()
    email = normalize_email(body.get("email"))
    password = str(body.get("password") or "")
    if not valid_email(email):
        raise ApiError(
            "Enter an email address like name@example.com.", code="invalid_email", field="email"
        )
    message = password_error(password)
    if message:
        raise ApiError(message, code="invalid_password", field="password")
    display_name = clean_display_name(body.get("display_name"))
    starting = int_field(body, "starting_cash_cents", required=False, code="invalid_starting_cash")
    starting = validate_starting_cash(
        starting if starting is not None else int(current_app.config["DEFAULT_STARTING_CASH_CENTS"])
    )
    db = get_session()
    user = User(
        email=email,
        password_hash=auth.hash_password(password),
        display_name=display_name,
        cash_cents=0,
        starting_cash_cents=starting,
        portfolio_epoch=1,
    )
    try:
        db.add(user)
        db.flush()
        deposit(db, user, starting)
        db.commit()
    except IntegrityError:
        db.rollback()
        return error("An account with that email already exists.", 409, "email_taken")
    auth.start_session(user)
    return jsonify({"user": user_json(user), "csrf_token": generate_csrf()}), 201


@bp.post("/auth/login")
def login():
    body = json_body()
    email = normalize_email(body.get("email"))
    password = str(body.get("password") or "")
    key = f"login:{auth.email_throttle_id(email)}|{auth.client_ip()}"
    remaining = auth.lock_remaining(key)
    if remaining:
        return error(
            f"Too many attempts. Try again in {remaining} seconds.", 429, "too_many_attempts"
        )
    user = get_session().scalar(select(User).where(User.email == email)) if email else None
    if not auth.verify_password(user, password):
        auth.record_failure(key)
        return error("Email or password is incorrect.", 401, "invalid_credentials")
    assert user is not None
    auth.clear_failures(key)
    auth.start_session(user)
    return jsonify({"user": user_json(user), "csrf_token": generate_csrf()})


@bp.post("/auth/logout")
def logout():
    auth.end_session()
    return jsonify({"ok": True, "csrf_token": generate_csrf()})


@bp.post("/auth/password-reset")
def request_password_reset():
    """Always 202 for valid input so the endpoint does not reveal which emails exist."""
    if not mailer.enabled():
        return error("Password reset by email is not available.", 503, "reset_unavailable")
    email = normalize_email(json_body().get("email"))
    if not valid_email(email):
        raise ApiError(
            "Enter an email address like name@example.com.", code="invalid_email", field="email"
        )
    email_id = auth.email_throttle_id(email)
    ip = auth.client_ip()
    retries = [
        consume_fixed_window(key, limit, window)
        for key, limit, window in (
            (
                f"reset:email-ip:{email_id}|{ip}",
                int(current_app.config["RATE_LIMIT_RESET_EMAIL_IP"]),
                timedelta(hours=1),
            ),
            (
                f"reset:ip:{ip}",
                int(current_app.config["RATE_LIMIT_RESET_IP"]),
                timedelta(hours=1),
            ),
            (
                f"reset:email:{email_id}",
                int(current_app.config["RATE_LIMIT_RESET_EMAIL"]),
                timedelta(hours=24),
            ),
        )
    ]
    if any(retries):
        return jsonify({"ok": True}), 202
    user = get_session().scalar(select(User).where(User.email == email))
    if user is not None:
        token = auth.create_reset_token(user)
        base = current_app.config.get("PUBLIC_BASE_URL") or "http://127.0.0.1:5000"
        minutes = current_app.config["PASSWORD_RESET_TTL_MINUTES"]
        mailer.send_in_background(
            current_app._get_current_object(),
            user.email,
            "Reset your BigBucks password",
            f"Use this link to choose a new password. It expires in {minutes} minutes and "
            f"works once.\n\n{base}/reset-password#token={token}\n\n"
            "If you did not ask for this, you can ignore this email.",
        )
    return jsonify({"ok": True}), 202


@bp.post("/auth/password-reset/confirm")
def confirm_password_reset():
    body = json_body()
    token = str(body.get("token") or "")
    password = str(body.get("password") or "")
    message = password_error(password)
    if message:
        raise ApiError(message, code="invalid_password", field="password")
    if not token or len(token) > 128 or auth.consume_reset_token(token, password) is None:
        return error("This reset link is invalid or has expired.", 400, "invalid_token")
    return jsonify({"ok": True})
