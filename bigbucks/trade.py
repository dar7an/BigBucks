"""Place paper trades at last close. One database transaction per fill."""

from __future__ import annotations

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .ledger import (
    InsufficientCash,
    InsufficientShares,
    InvalidQuantity,
    LedgerError,
    UnknownTicker,
    cash_balance,
    execute_trade,
)
from .market import MarketDataError, ensure_history, known_tickers
from .validation import parse_share_quantity, valid_ticker

bp = Blueprint("trade", __name__)


@bp.route("/trade", methods=["GET", "POST"])
@login_required
def trade():
    tickers = known_tickers()
    form = {
        "ticker": request.args.get("ticker", "").upper(),
        "numShares": "",
        "buyOrSell": "buy",
    }

    def render_form():
        return render_template(
            "trade.html",
            cash=cash_balance(g.user["id"]),
            starting_cash=float(current_app.config["STARTING_CASH"]),
            tickers=tickers,
            form=form,
        )

    if request.method == "POST":
        form["ticker"] = request.form.get("ticker", "").strip().upper()
        form["buyOrSell"] = request.form.get("buyOrSell", "buy").strip().lower()
        raw_qty = request.form.get("numShares", "").strip()
        form["numShares"] = raw_qty
        if not valid_ticker(form["ticker"]):
            flash("Enter a ticker using 1–10 letters, numbers, dots, or hyphens.", "error")
            return render_form()
        quantity = parse_share_quantity(raw_qty)
        if quantity is None:
            flash("Enter a whole number of shares from 1 to 1,000,000.", "error")
            return render_form()
        try:
            ensure_history(form["ticker"])
            result = execute_trade(g.user["id"], form["ticker"], quantity, form["buyOrSell"])
        except (
            InsufficientCash,
            InsufficientShares,
            InvalidQuantity,
            UnknownTicker,
            LedgerError,
            MarketDataError,
        ) as exc:
            flash(str(exc), "error")
            return render_form()
        verb = "Bought" if result["side"] == "buy" else "Sold"
        flash(
            f"{verb} {result['quantity']:,} {result['ticker']} at ${result['unit_price']:,.2f} "
            f"(${result['total_price']:,.2f}).",
            "success",
        )
        return redirect(url_for("home.dashboard"))
    return render_form()
