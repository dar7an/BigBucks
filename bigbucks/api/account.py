from __future__ import annotations

from flask import current_app, g, jsonify, session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import auth, ledger
from ..db import get_session
from ..models import Position, User
from ..money import micros_to_str
from ..validation import normalize_email, password_error, valid_email
from . import ApiError, bp, enforce_rate_limit, error, int_field, json_body, login_required
from .auth_routes import clean_display_name, user_json, validate_starting_cash


def _require_password(body: dict) -> None:
    if not auth.verify_password(g.user, str(body.get("current_password") or "")):
        raise ApiError(
            "Current password is incorrect.", 403, "incorrect_password", "current_password"
        )


@bp.patch("/account")
@login_required
def update_profile():
    body = json_body()
    if "display_name" not in body:
        raise ApiError("Nothing to update.")
    g.user.display_name = clean_display_name(body.get("display_name"))
    get_session().commit()
    return jsonify({"user": user_json(g.user)})


@bp.post("/account/email")
@login_required
def change_email():
    body = json_body()
    _require_password(body)
    email = normalize_email(body.get("email"))
    if not valid_email(email):
        raise ApiError(
            "Enter an email address like name@example.com.", code="invalid_email", field="email"
        )
    db = get_session()
    g.user.email = email
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return error("That email is already in use.", 409, "email_taken")
    return jsonify({"user": user_json(g.user)})


@bp.post("/account/password")
@login_required
def change_password():
    body = json_body()
    _require_password(body)
    new = str(body.get("new_password") or "")
    message = password_error(new)
    if message:
        raise ApiError(message, code="invalid_password", field="new_password")
    db = get_session()
    g.user.password_hash = auth.hash_password(new)
    auth.revoke_other_sessions(g.user.id, auth.current_session_hash())
    db.commit()
    return jsonify({"ok": True})


@bp.post("/account/reset")
@login_required
def reset_portfolio():
    body = json_body()
    if body.get("confirm") is not True:
        raise ApiError('Send "confirm": true to reset your portfolio.')
    starting = int_field(body, "starting_cash_cents", required=False, code="invalid_starting_cash")
    starting = validate_starting_cash(
        starting if starting is not None else g.user.starting_cash_cents
    )
    user = ledger.reset_portfolio(g.user.id, starting)
    return jsonify({"user": user_json(user), "portfolio": ledger.portfolio(user)})


@bp.get("/account/export")
@login_required
def export_account():
    limited = enforce_rate_limit(
        "export",
        int(current_app.config["RATE_LIMIT_EXPORT_PER_USER"]),
        int(current_app.config["RATE_LIMIT_EXPORT_PER_IP"]),
    )
    if limited is not None:
        return limited
    user = g.user
    if ledger.entry_count(user, epoch_only=False) > int(current_app.config["EXPORT_MAX_ENTRIES"]):
        return error(
            "The account export is too large; contact the operator for an export.",
            413,
            "export_too_large",
        )
    positions = get_session().scalars(select(Position).where(Position.user_id == user.id))
    payload = {
        "user": user_json(user),
        "cash_cents": user.cash_cents,
        "portfolio_epoch": user.portfolio_epoch,
        "positions": [
            {
                "ticker": p.ticker,
                "quantity": micros_to_str(p.quantity_micros),
                "quantity_micros": p.quantity_micros,
                "cost_cents": p.cost_cents,
            }
            for p in positions
        ],
        "ledger": [
            {**ledger.entry_json(e), "epoch": e.epoch}
            for e in ledger.iter_entries(user, epoch_only=False)
        ],
    }
    response = jsonify(payload)
    response.headers["Content-Disposition"] = "attachment; filename=bigbucks-export.json"
    return response


@bp.delete("/account")
@login_required
def delete_account():
    body = json_body()
    _require_password(body)
    db = get_session()
    user = db.get(User, g.user.id)
    db.delete(user)
    db.commit()
    session.clear()
    return jsonify({"ok": True})
