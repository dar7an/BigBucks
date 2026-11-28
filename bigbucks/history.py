"""User transaction history."""

from __future__ import annotations

from flask import Blueprint, g, render_template, request

from .auth import login_required
from .ledger import transactions_for

bp = Blueprint("history", __name__, url_prefix="/history")
PAGE_SIZE = 50


@bp.route("/")
@login_required
def history():
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    trades = transactions_for(g.user["id"], limit=PAGE_SIZE + 1, offset=(page - 1) * PAGE_SIZE)
    has_next = len(trades) > PAGE_SIZE
    return render_template(
        "history.html",
        trades=trades[:PAGE_SIZE],
        page=page,
        has_next=has_next,
        has_previous=page > 1,
    )
