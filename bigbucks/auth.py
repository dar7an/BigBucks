"""Authentication, session, and access control."""

from __future__ import annotations

import functools
import hashlib
import sqlite3
import time
from collections.abc import Callable
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.exceptions import abort
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .validation import (
    MAX_NAME_LENGTH,
    USERNAME_RE,
    password_error,
    valid_email,
)

bp = Blueprint("auth", __name__, url_prefix="/auth")

MAX_LOGIN_FAILURES = 5
LOGIN_LOCK_SECONDS = 60
LOGIN_WINDOW_SECONDS = 10 * 60
_DUMMY_PASSWORD_HASH = generate_password_hash("bigbucks-dummy-password")


def is_safe_redirect_target(target: str, host: str) -> bool:
    """Allow relative redirects, or absolute redirects back to this host."""
    if not target or len(target) > 2048 or "\\" in target:
        return False
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return parts.scheme in {"http", "https"} and parts.netloc == host
    return target.startswith("/") and not target.startswith("//")


def auth_stamp(user) -> str:
    return hashlib.sha256(user["password_hash"].encode("utf-8")).hexdigest()


def load_logged_in_user() -> None:
    if request.endpoint == "static":
        g.user = None
        return
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or session.get("auth_stamp") != auth_stamp(user):
        session.clear()
        g.user = None
        return
    g.user = user


def login_required(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _validate_register(
    username: str, first: str, last: str, email: str, password: str
) -> str | None:
    if not all([username, first, last, email, password]):
        return "Fill in every field to create an account."
    if not USERNAME_RE.fullmatch(username):
        return "Usernames start with a letter and use 3–32 letters, numbers, or underscores."
    if len(first) > MAX_NAME_LENGTH or len(last) > MAX_NAME_LENGTH:
        return f"Names must be shorter than {MAX_NAME_LENGTH} characters."
    if not valid_email(email):
        return "Enter an email address like name@example.com."
    return password_error(password)


def _ensure_login_attempt_table() -> None:
    get_db().execute(
        """CREATE TABLE IF NOT EXISTS login_attempts (
            attempt_key TEXT PRIMARY KEY,
            failures INTEGER NOT NULL,
            first_failure REAL NOT NULL,
            locked_until REAL NOT NULL DEFAULT 0
        )"""
    )


def _login_attempt_key(username: str) -> str:
    return f"{username.strip().lower()}|{request.remote_addr or 'unknown'}"


def _login_lock_remaining(key: str) -> int:
    _ensure_login_attempt_table()
    row = (
        get_db()
        .execute("SELECT locked_until FROM login_attempts WHERE attempt_key = ?", (key,))
        .fetchone()
    )
    if not row:
        return 0
    return max(0, int(float(row["locked_until"]) - time.time()))


def _record_login_failure(key: str) -> None:
    _ensure_login_attempt_table()
    now = time.time()
    db = get_db()
    row = db.execute(
        "SELECT failures, first_failure FROM login_attempts WHERE attempt_key = ?", (key,)
    ).fetchone()
    if row and now - float(row["first_failure"]) <= LOGIN_WINDOW_SECONDS:
        failures = int(row["failures"]) + 1
        first_failure = float(row["first_failure"])
    else:
        failures = 1
        first_failure = now
    locked_until = now + LOGIN_LOCK_SECONDS if failures >= MAX_LOGIN_FAILURES else 0.0
    db.execute(
        """INSERT INTO login_attempts (attempt_key, failures, first_failure, locked_until)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(attempt_key) DO UPDATE SET
             failures = excluded.failures,
             first_failure = excluded.first_failure,
             locked_until = excluded.locked_until""",
        (key, failures, first_failure, locked_until),
    )


def _clear_login_failures(key: str) -> None:
    _ensure_login_attempt_table()
    get_db().execute("DELETE FROM login_attempts WHERE attempt_key = ?", (key,))


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("home.dashboard"))
    form = {"username": "", "firstname": "", "lastname": "", "email": ""}
    if request.method == "POST":
        form["username"] = request.form.get("username", "").strip()
        form["firstname"] = request.form.get("firstname", "").strip()
        form["lastname"] = request.form.get("lastname", "").strip()
        form["email"] = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        message = _validate_register(
            form["username"], form["firstname"], form["lastname"], form["email"], password
        )
        if message:
            flash(message, "error")
            return render_template("auth/register.html", form=form)
        db = get_db()
        starting = float(current_app.config["STARTING_CASH"])
        try:
            db.execute(
                """INSERT INTO users
                   (username, first_name, last_name, email, password_hash, cash_balance, role)
                   VALUES (?, ?, ?, ?, ?, ?, 'user')""",
                (
                    form["username"],
                    form["firstname"],
                    form["lastname"],
                    form["email"],
                    generate_password_hash(password),
                    starting,
                ),
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash("That username or email is already registered. Log in or pick another.", "error")
            return render_template("auth/register.html", form=form)
        flash(
            f"Account created. Log in to start with ${starting:,.0f} virtual cash.",
            "success",
        )
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("home.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        attempt_key = _login_attempt_key(username)
        remaining = _login_lock_remaining(attempt_key)
        if remaining:
            flash(f"Too many failed attempts. Try again in {remaining} seconds.", "error")
            return render_template("auth/login.html", username=username), 429
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        password_hash = user["password_hash"] if user else _DUMMY_PASSWORD_HASH
        password_matches = check_password_hash(password_hash, password)
        if user is None or not password_matches:
            _record_login_failure(attempt_key)
            flash("That username and password did not match. Try again.", "error")
            return render_template("auth/login.html", username=username)
        _clear_login_failures(attempt_key)
        session.clear()
        session["user_id"] = user["id"]
        session["auth_stamp"] = auth_stamp(user)
        session.permanent = True
        nxt = request.args.get("next") or request.form.get("next")
        if nxt and is_safe_redirect_target(nxt, request.host):
            return redirect(nxt)
        if user["role"] == "admin":
            return redirect(url_for("admin.summary"))
        return redirect(url_for("home.dashboard"))
    return render_template("auth/login.html", username="")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You are logged out.", "success")
    return redirect(url_for("auth.login"))
