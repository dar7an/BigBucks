"""Account settings. Sensitive changes require the current password."""

from __future__ import annotations

import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .auth import auth_stamp, login_required
from .db import get_db
from .validation import password_error, valid_email

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.route("/", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        intent = request.form.get("intent", "")
        db = get_db()
        if intent == "email":
            email = request.form.get("email", "").strip().lower()
            current = request.form.get("email_current_password", "")
            if not check_password_hash(g.user["password_hash"], current):
                flash("Current password is incorrect.", "error")
                return render_template("account.html")
            if not valid_email(email):
                flash("Enter an email address like name@example.com.", "error")
                return render_template("account.html")
            try:
                db.execute("UPDATE users SET email = ? WHERE id = ?", (email, g.user["id"]))
                db.commit()
            except sqlite3.IntegrityError:
                flash("That email is already in use.", "error")
                return render_template("account.html")
            flash("Email updated.", "success")
            return redirect(url_for("account.account"))
        if intent == "password":
            current = request.form.get("current_password", "")
            new = request.form.get("password", "")
            confirm = request.form.get("password_confirm", "")
            if not check_password_hash(g.user["password_hash"], current):
                flash("Current password is incorrect.", "error")
                return render_template("account.html")
            message = password_error(new)
            if message:
                flash(message, "error")
                return render_template("account.html")
            if new != confirm:
                flash("New password and confirmation do not match.", "error")
                return render_template("account.html")
            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new), g.user["id"]),
            )
            db.commit()
            user = db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone()
            session["auth_stamp"] = auth_stamp(user)
            flash("Password updated. Other sessions have been signed out.", "success")
            return redirect(url_for("account.account"))
        flash("Nothing to update.", "error")
    return render_template("account.html")
