from __future__ import annotations

import csv
import io
from datetime import timedelta

from flask import Response, g, jsonify, request

from .. import ledger
from ..market import MarketDataError, ProviderUnavailable, UnknownSymbol
from ..market.service import (
    QuoteUnavailable,
    get_bars,
    get_quote,
    instrument_json,
    search,
    today_utc,
)
from ..money import MAX_ORDER_CENTS, QuantityError, micros_to_str, parse_quantity
from ..validation import normalize_ticker, valid_ticker
from . import ApiError, bp, error, int_field, json_body, login_required

SERIES_RANGES = {"1m": 30, "3m": 91, "1y": 365, "5y": 5 * 365}
FILL_POLICY = "Filled at the delayed reference price shown, as of its timestamp."


def _order_payload(entry, replayed: bool) -> dict:
    return {"order": ledger.entry_json(entry), "replayed": replayed, "fill_policy": FILL_POLICY}


def _market_error(exc: MarketDataError):
    if isinstance(exc, UnknownSymbol):
        return error(str(exc), 404, "unknown_symbol")
    if isinstance(exc, ProviderUnavailable | QuoteUnavailable):
        return error(str(exc), 503, "market_data_unavailable")
    return error(str(exc), 400, "invalid_symbol")


@bp.get("/portfolio")
@login_required
def portfolio():
    return jsonify(ledger.portfolio(g.user))


@bp.get("/portfolio/history")
@login_required
def portfolio_history():
    range_key = request.args.get("range", "3m")
    if range_key not in {*ledger.RANGES, "all"}:
        raise ApiError("range must be one of 1m, 3m, 1y, all.")
    return jsonify(ledger.history(g.user, range_key))


@bp.get("/search")
@login_required
def search_symbols():
    query = request.args.get("q", "").strip()
    if not 1 <= len(query) <= 50:
        raise ApiError("Search for 1–50 characters.")
    try:
        results = search(query)
    except MarketDataError as exc:
        return _market_error(exc)
    return jsonify({"query": query, "results": [r.as_json() for r in results]})


@bp.get("/markets/<ticker>")
@login_required
def market_detail(ticker: str):
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        return error("Enter a valid ticker symbol.", 400, "invalid_symbol")
    range_key = request.args.get("range", "1y")
    if range_key not in SERIES_RANGES:
        raise ApiError("range must be one of 1m, 3m, 1y, 5y.")
    try:
        quote = get_quote(ticker)
    except MarketDataError as exc:
        return _market_error(exc)
    series_stale = False
    points: list[dict] = []
    try:
        series = get_bars(ticker, today_utc() - timedelta(days=SERIES_RANGES[range_key]))
        series_stale = series.stale
        points = [{"date": b.date.isoformat(), "close_cents": b.close_cents} for b in series.bars]
    except MarketDataError:
        series_stale = True
    return jsonify(
        {
            "instrument": instrument_json(ticker),
            "quote": quote.as_json(),
            "series": {"range": range_key, "points": points, "stale": series_stale},
            "position": ledger.market_position(g.user, ticker, quote),
            "cash_cents": g.user.cash_cents,
        }
    )


def _parse_order(body: dict) -> ledger.OrderRequest:
    ticker = normalize_ticker(body.get("ticker"))
    if not valid_ticker(ticker):
        raise ApiError("Enter a valid ticker symbol.", code="invalid_symbol")
    side = str(body.get("side") or "").lower()
    if side not in {"buy", "sell"}:
        raise ApiError("side must be buy or sell.")
    mode = str(body.get("mode") or "shares").lower()
    key = str(body.get("idempotency_key") or "")
    if not ledger.IDEMPOTENCY_RE.fullmatch(key):
        raise ApiError("idempotency_key must be 8–64 characters (letters, digits, _ - . :).")
    quantity = amount = None
    if mode == "shares":
        try:
            quantity = parse_quantity(body.get("quantity"))
        except QuantityError as exc:
            raise ApiError(str(exc), code="invalid_quantity") from exc
    elif mode == "dollars":
        amount = int_field(body, "amount_cents")
        assert amount is not None
        if amount <= 0:
            raise ApiError("Enter an amount greater than $0.", code="invalid_amount")
        if amount > MAX_ORDER_CENTS:
            raise ApiError("Orders are limited to $10,000,000.", code="invalid_amount")
    else:
        raise ApiError("mode must be shares or dollars.")
    return ledger.OrderRequest(ticker, side, mode, quantity, amount, key)


@bp.post("/orders")
@login_required
def place_order():
    order = _parse_order(json_body())
    existing = ledger.find_idempotent(g.user.id, order.idempotency_key)
    if existing is not None:
        if not order.matches(existing):
            return error(
                "This idempotency key was already used for a different order.",
                409,
                "idempotency_conflict",
            )
        return jsonify(_order_payload(existing, True))
    try:
        quote = get_quote(order.ticker, require_fresh=True)
    except MarketDataError as exc:
        return _market_error(exc)
    try:
        entry, replayed = ledger.place_order(g.user.id, order, quote)
    except ledger.LedgerError as exc:
        return error(str(exc), exc.status, exc.code)
    return (
        jsonify(_order_payload(entry, replayed)),
        200 if replayed else 201,
    )


@bp.get("/activity")
@login_required
def activity():
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    return jsonify(ledger.activity(g.user, page))


CSV_FIELDS = [
    "id",
    "created_at",
    "kind",
    "ticker",
    "quantity",
    "price",
    "amount",
    "cash_after",
    "realized_pnl",
    "order_mode",
    "quote_source",
    "quote_as_of",
]


def _cents(value: int | None) -> str:
    if value is None:
        return ""
    sign = "-" if value < 0 else ""
    return f"{sign}{abs(value) // 100}.{abs(value) % 100:02d}"


def _safe_cell(value: str) -> str:
    """Neutralize spreadsheet formula injection."""
    return "'" + value if value[:1] in {"=", "+", "-", "@"} and not value[1:2].isdigit() else value


@bp.get("/activity/export.csv")
@login_required
def activity_csv():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_FIELDS)
    for e in ledger.all_entries(g.user):
        writer.writerow(
            [
                e.id,
                e.created_at.isoformat(),
                e.kind,
                _safe_cell(e.ticker or ""),
                micros_to_str(e.quantity_micros) if e.quantity_micros else "",
                _cents(e.price_cents),
                _cents(e.cash_delta_cents),
                _cents(e.cash_after_cents),
                _cents(e.realized_pnl_cents),
                e.order_mode or "",
                e.quote_source or "",
                e.quote_as_of.isoformat() if e.quote_as_of else "",
            ]
        )
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=bigbucks-activity.csv"},
    )
