"""JSON API for the React trading interface."""

from __future__ import annotations

import functools
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime

from flask import Blueprint, current_app, g, jsonify, request, session
from flask_wtf.csrf import generate_csrf
from werkzeug.security import check_password_hash, generate_password_hash

from .analytics import aligned_pair, cumulative_from_t0
from .auth import (
    _clear_login_failures,
    _login_attempt_key,
    _login_lock_remaining,
    _record_login_failure,
    _validate_register,
    auth_stamp,
)
from .db import get_db
from .ledger import (
    InsufficientCash,
    InsufficientShares,
    InvalidQuantity,
    LedgerError,
    UnknownTicker,
    account_snapshot,
    execute_trade,
    holdings,
    list_users,
    system_holdings,
    tape_for_day,
    transactions_for,
    unique_held_tickers,
)
from .market import MarketDataError, ensure_history, known_tickers, price_series, quote_bundle
from .metrics import build_report
from .validation import parse_share_quantity, password_error, valid_email, valid_ticker

bp = Blueprint("api", __name__, url_prefix="/api/v1")
PAGE_SIZE = 50


def error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def user_json(user) -> dict:
    return {
        "id": int(user["id"]),
        "username": user["username"],
        "first_name": user["first_name"],
        "last_name": user["last_name"],
        "email": user["email"],
        "role": user["role"],
    }


def api_login_required(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return error("Authentication required.", 401)
        return view(*args, **kwargs)

    return wrapped


def api_admin_required(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return error("Authentication required.", 401)
        if g.user["role"] != "admin":
            return error("Administrator access required.", 403)
        return view(*args, **kwargs)

    return wrapped


def json_body() -> dict:
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


@bp.get("/auth/me")
def me():
    payload = {"user": user_json(g.user) if g.user else None, "csrf_token": generate_csrf()}
    return jsonify(payload)


@bp.post("/auth/register")
def register():
    body = json_body()
    username = str(body.get("username", "")).strip()
    first = str(body.get("first_name", "")).strip()
    last = str(body.get("last_name", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    message = _validate_register(username, first, last, email, password)
    if message:
        return error(message)
    starting = float(current_app.config["STARTING_CASH"])
    try:
        get_db().execute(
            """INSERT INTO users
               (username, first_name, last_name, email, password_hash, cash_balance, role)
               VALUES (?, ?, ?, ?, ?, ?, 'user')""",
            (username, first, last, email, generate_password_hash(password), starting),
        )
        get_db().commit()
    except sqlite3.IntegrityError:
        return error("That username or email is already registered.", 409)
    return jsonify({"ok": True, "starting_cash": starting})


@bp.post("/auth/login")
def login():
    body = json_body()
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    key = _login_attempt_key(username)
    remaining = _login_lock_remaining(key)
    if remaining:
        return error(f"Too many failed attempts. Try again in {remaining} seconds.", 429)
    user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    from .auth import _DUMMY_PASSWORD_HASH

    password_hash = user["password_hash"] if user else _DUMMY_PASSWORD_HASH
    if user is None or not check_password_hash(password_hash, password):
        _record_login_failure(key)
        return error("That username and password did not match. Try again.", 401)
    _clear_login_failures(key)
    session.clear()
    session["user_id"] = user["id"]
    session["auth_stamp"] = auth_stamp(user)
    session.permanent = True
    return jsonify({"user": user_json(user), "csrf_token": generate_csrf()})


@bp.post("/auth/logout")
def logout():
    session.clear()
    return jsonify({"ok": True, "csrf_token": generate_csrf()})


@bp.get("/portfolio")
@api_login_required
def portfolio():
    snap = account_snapshot(g.user["id"], float(current_app.config["STARTING_CASH"]))
    return jsonify(snap)


@bp.get("/tickers")
@api_login_required
def tickers():
    return jsonify({"tickers": known_tickers()})


@bp.get("/quote/<ticker>")
@api_login_required
def quote(ticker: str):
    try:
        return jsonify(quote_bundle(ticker))
    except MarketDataError as exc:
        return error(str(exc), 404)


@bp.get("/series/<ticker>")
@api_login_required
def series(ticker: str):
    rows = price_series(ticker.upper())
    if not rows:
        return error(f"No history for {ticker.upper()}.", 404)
    prices = [float(r["adj_close_price"]) for r in rows]
    return jsonify(
        {
            "ticker": ticker.upper(),
            "dates": [r["closing_date"] for r in rows],
            "adj_close": prices,
            "cumulative": cumulative_from_t0(prices).tolist(),
        }
    )


@bp.get("/compare/<ticker>")
@api_login_required
def compare(ticker: str):
    ticker = ticker.upper()
    stock_rows = price_series(ticker)
    spy_rows = price_series("SPY")
    if not stock_rows or not spy_rows:
        return error("Need history for both the ticker and SPY.", 404)
    aligned = aligned_pair(
        [r["closing_date"] for r in stock_rows],
        [float(r["adj_close_price"]) for r in stock_rows],
        [r["closing_date"] for r in spy_rows],
        [float(r["adj_close_price"]) for r in spy_rows],
    )
    aligned["ticker"] = ticker
    aligned["benchmark"] = "SPY"
    return jsonify(aligned)


@bp.post("/trade")
@api_login_required
def trade():
    body = json_body()
    ticker = str(body.get("ticker", "")).strip().upper()
    side = str(body.get("side", "")).strip().lower()
    if not valid_ticker(ticker):
        return error("Enter a ticker using 1–10 letters, numbers, dots, or hyphens.")
    quantity = parse_share_quantity(str(body.get("quantity", "")).strip())
    if quantity is None:
        return error("Enter a whole number of shares from 1 to 1,000,000.")
    try:
        ensure_history(ticker)
        result = execute_trade(g.user["id"], ticker, quantity, side)
    except (
        InsufficientCash,
        InsufficientShares,
        InvalidQuantity,
        UnknownTicker,
        LedgerError,
        MarketDataError,
    ) as exc:
        return error(str(exc))
    return jsonify(
        {
            "trade": result,
            "portfolio": account_snapshot(g.user["id"], float(current_app.config["STARTING_CASH"])),
        }
    )


def report_or_error(rows: list[dict], equal_weight: bool = False):
    try:
        report = build_report(rows, equal_weight=equal_weight)
    except ValueError as exc:
        return None, error(str(exc), 422)
    return report.to_template(), None


@bp.get("/metrics")
@api_login_required
def metrics():
    rows = holdings(g.user["id"])
    if len(rows) < 2:
        return error(
            "Hold at least two tickers to view correlation, Sharpe, and the frontier.", 422
        )
    payload, failure = report_or_error(rows)
    return failure or jsonify(payload)


@bp.get("/history")
@api_login_required
def history():
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    rows = transactions_for(g.user["id"], limit=PAGE_SIZE + 1, offset=(page - 1) * PAGE_SIZE)
    return jsonify(
        {
            "trades": rows[:PAGE_SIZE],
            "page": page,
            "has_next": len(rows) > PAGE_SIZE,
            "has_previous": page > 1,
        }
    )


@bp.post("/account")
@api_login_required
def account():
    body = json_body()
    intent = str(body.get("intent", ""))
    db = get_db()
    if intent == "email":
        email = str(body.get("email", "")).strip().lower()
        if not check_password_hash(g.user["password_hash"], str(body.get("current_password", ""))):
            return error("Current password is incorrect.", 403)
        if not valid_email(email):
            return error("Enter an email address like name@example.com.")
        try:
            db.execute("UPDATE users SET email = ? WHERE id = ?", (email, g.user["id"]))
            db.commit()
        except sqlite3.IntegrityError:
            return error("That email is already in use.", 409)
        return jsonify({"ok": True})
    if intent == "password":
        current = str(body.get("current_password", ""))
        new = str(body.get("password", ""))
        confirm = str(body.get("password_confirm", ""))
        if not check_password_hash(g.user["password_hash"], current):
            return error("Current password is incorrect.", 403)
        message = password_error(new)
        if message:
            return error(message)
        if new != confirm:
            return error("New password and confirmation do not match.")
        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new), g.user["id"]),
        )
        db.commit()
        user = db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone()
        session["auth_stamp"] = auth_stamp(user)
        return jsonify({"ok": True})
    return error("Nothing to update.")


@bp.get("/admin/summary")
@api_admin_required
def admin_summary():
    today = datetime.now(UTC).date().isoformat()
    return jsonify({"date": today, "tape": tape_for_day(today), "users": list_users()})


@bp.get("/admin/holdings")
@api_admin_required
def admin_holdings():
    return jsonify({"holdings": system_holdings()})


@bp.get("/admin/analysis")
@api_admin_required
def admin_analysis():
    tickers = unique_held_tickers()
    if len(tickers) < 2:
        return error("The system needs at least two distinct held tickers to plot a frontier.", 422)
    rows = [{"ticker": t, "quantity": 1} for t in tickers]
    payload, failure = report_or_error(rows, equal_weight=True)
    if failure:
        return failure
    payload["equal_weight_note"] = (
        "This system view equally weights unique held tickers. It is not a market portfolio."
    )
    return jsonify(payload)


@bp.get("/admin/users/<int:user_id>/metrics")
@api_admin_required
def admin_user_metrics(user_id: int):
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        return error("User not found.", 404)
    rows = holdings(user_id)
    if len(rows) < 2:
        return error(f"{user['username']} needs at least two holdings for metrics.", 422)
    payload, failure = report_or_error(rows)
    if failure:
        return failure
    payload["subject"] = user_json(user)
    return jsonify(payload)
