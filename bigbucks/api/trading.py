from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, timedelta

from flask import Response, current_app, g, jsonify, request, stream_with_context

from .. import ledger
from ..market import MarketDataError, ProviderUnavailable, UnknownSymbol
from ..market.service import (
    QuoteUnavailable,
    UnsupportedInstrument,
    get_bars,
    get_quote,
    instrument_json,
    search,
    today_utc,
)
from ..money import MAX_ORDER_CENTS, QuantityError, micros_to_str, parse_quantity
from ..validation import normalize_ticker, valid_ticker
from . import ApiError, bp, enforce_rate_limit, error, int_field, json_body, login_required

SERIES_RANGES = {"1m": 30, "3m": 91, "1y": 365, "5y": 5 * 365}
FILL_POLICY = (
    "Immediate paper fill at the reviewed reference price and time when that quote remains "
    "authoritative; spread, liquidity, slippage, commissions, and taxes are not modeled."
)


def _order_payload(entry, replayed: bool) -> dict:
    return {"order": ledger.entry_json(entry), "replayed": replayed, "fill_policy": FILL_POLICY}


def _market_error(exc: MarketDataError):
    if isinstance(exc, UnknownSymbol):
        return error(str(exc), 404, "unknown_symbol")
    if isinstance(exc, UnsupportedInstrument):
        return error(str(exc), 422, "unsupported_instrument")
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
        raise ApiError("range must be one of 1m, 3m, 1y, all.", code="invalid_range", field="range")
    return jsonify(ledger.history(g.user, range_key))


@bp.get("/search")
@login_required
def search_symbols():
    limited = enforce_rate_limit(
        "search",
        int(current_app.config["RATE_LIMIT_SEARCH_PER_USER"]),
        int(current_app.config["RATE_LIMIT_SEARCH_PER_IP"]),
    )
    if limited is not None:
        return limited
    query = request.args.get("q", "").strip()
    if not 1 <= len(query) <= 50:
        raise ApiError("Search for 1–50 characters.", code="invalid_search_query", field="q")
    try:
        results = search(query)
    except MarketDataError as exc:
        return _market_error(exc)
    return jsonify({"query": query, "results": [r.as_json() for r in results]})


@bp.get("/markets/<ticker>")
@login_required
def market_detail(ticker: str):
    limited = enforce_rate_limit(
        "market",
        int(current_app.config["RATE_LIMIT_MARKET_PER_USER"]),
        int(current_app.config["RATE_LIMIT_MARKET_PER_IP"]),
    )
    if limited is not None:
        return limited
    ticker = normalize_ticker(ticker)
    if not valid_ticker(ticker):
        return error("Enter a valid ticker symbol.", 400, "invalid_symbol")
    range_key = request.args.get("range", "1y")
    if range_key not in SERIES_RANGES:
        raise ApiError("range must be one of 1m, 3m, 1y, 5y.", code="invalid_range", field="range")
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
        raise ApiError("side must be buy or sell.", code="invalid_order_side", field="side")
    mode = str(body.get("mode") or "shares").lower()
    key = str(body.get("idempotency_key") or "")
    if not ledger.IDEMPOTENCY_RE.fullmatch(key):
        raise ApiError(
            "idempotency_key must be 8–64 characters (letters, digits, _ - . :).",
            code="invalid_idempotency_key",
            field="idempotency_key",
        )
    quantity = amount = None
    if mode == "shares":
        try:
            quantity = parse_quantity(body.get("quantity"))
        except QuantityError as exc:
            raise ApiError(str(exc), code="invalid_quantity", field="quantity") from exc
    elif mode == "dollars":
        amount = int_field(body, "amount_cents", code="invalid_amount")
        assert amount is not None
        if amount <= 0:
            raise ApiError(
                "Enter an amount greater than $0.", code="invalid_amount", field="amount_cents"
            )
        if amount > MAX_ORDER_CENTS:
            raise ApiError(
                "Orders are limited to $10,000,000.", code="invalid_amount", field="amount_cents"
            )
    else:
        raise ApiError("mode must be shares or dollars.", code="invalid_order_mode", field="mode")
    reviewed_price = int_field(body, "reviewed_price_cents", code="invalid_reviewed_quote")
    assert reviewed_price is not None
    if reviewed_price <= 0:
        raise ApiError(
            "reviewed_price_cents must be positive.",
            code="invalid_reviewed_quote",
            field="reviewed_price_cents",
        )
    try:
        reviewed_as_of = datetime.fromisoformat(str(body.get("reviewed_as_of") or ""))
    except ValueError as exc:
        raise ApiError(
            "reviewed_as_of must be the ISO timestamp from the reviewed quote.",
            code="invalid_reviewed_quote",
            field="reviewed_as_of",
        ) from exc
    if reviewed_as_of.tzinfo is None:
        raise ApiError(
            "reviewed_as_of must include a timezone.",
            code="invalid_reviewed_quote",
            field="reviewed_as_of",
        )
    reviewed_as_of = reviewed_as_of.astimezone(UTC)
    return ledger.OrderRequest(
        ticker, side, mode, quantity, amount, key, reviewed_price, reviewed_as_of
    )


@bp.post("/orders")
@login_required
def place_order():
    limited = enforce_rate_limit(
        "orders",
        int(current_app.config["RATE_LIMIT_ORDER_PER_USER"]),
        int(current_app.config["RATE_LIMIT_ORDER_PER_IP"]),
    )
    if limited is not None:
        return limited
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
    if quote.price_cents != order.reviewed_price_cents or quote.as_of != order.reviewed_as_of:
        return jsonify(
            {
                "error": "The price changed while you were reviewing. Review the current quote before submitting again.",
                "code": "quote_changed",
                "quote": quote.as_json(),
            }
        ), 409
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
    entry_type = request.args.get("type", "all")
    if entry_type not in {"all", "buy", "sell", "deposit"}:
        raise ApiError(
            "type must be one of all, buy, sell, deposit.",
            code="invalid_activity_type",
            field="type",
        )
    return jsonify(ledger.activity(g.user, page, entry_type=entry_type))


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
    return "'" + value if value[:1] in {"=", "+", "-", "@"} else value


@bp.get("/activity/export.csv")
@login_required
def activity_csv():
    limited = enforce_rate_limit(
        "export",
        int(current_app.config["RATE_LIMIT_EXPORT_PER_USER"]),
        int(current_app.config["RATE_LIMIT_EXPORT_PER_IP"]),
    )
    if limited is not None:
        return limited
    if ledger.entry_count(g.user) > int(current_app.config["EXPORT_MAX_ENTRIES"]):
        return error(
            "The activity export is too large; contact the operator for an export.",
            413,
            "export_too_large",
        )

    def generate():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(CSV_FIELDS)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)
        for e in ledger.iter_entries(g.user):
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
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)

    return Response(
        stream_with_context(generate()),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=bigbucks-activity.csv"},
    )
