"""Atomic paper-trading ledger and portfolio read models."""

from __future__ import annotations

from datetime import date, timedelta

from .db import get_db, immediate_transaction
from .market import get_last_price


class LedgerError(Exception):
    """User-facing trade failure."""


class InsufficientCash(LedgerError):
    pass


class InsufficientShares(LedgerError):
    pass


class UnknownTicker(LedgerError):
    pass


class InvalidQuantity(LedgerError):
    pass


def cash_balance(user_id: int) -> float:
    row = get_db().execute("SELECT cash_balance FROM users WHERE id = ?", (user_id,)).fetchone()
    return float(row["cash_balance"]) if row else 0.0


def holdings(user_id: int) -> list[dict]:
    rows = (
        get_db()
        .execute(
            """SELECT ticker, quantity FROM holdings
           WHERE user_id = ? AND quantity > 0
           ORDER BY ticker""",
            (user_id,),
        )
        .fetchall()
    )
    return [dict(r) for r in rows]


def holding_qty(user_id: int, ticker: str) -> int:
    row = (
        get_db()
        .execute(
            "SELECT quantity FROM holdings WHERE user_id = ? AND ticker = ?",
            (user_id, ticker.upper()),
        )
        .fetchone()
    )
    return int(row["quantity"]) if row else 0


def average_costs(user_id: int) -> dict[str, float]:
    """Running average cost by ticker from one ordered journal scan."""
    rows = (
        get_db()
        .execute(
            """SELECT ticker, side, quantity, unit_price FROM transactions
           WHERE user_id = ?
           ORDER BY id ASC""",
            (user_id,),
        )
        .fetchall()
    )
    state: dict[str, list[float]] = {}
    for row in rows:
        ticker = row["ticker"]
        qty, cost = state.get(ticker, [0, 0.0])
        q = int(row["quantity"])
        px = float(row["unit_price"])
        if row["side"] == "buy":
            cost += q * px
            qty += q
        elif qty > 0:
            avg = cost / qty
            sell = min(q, qty)
            cost -= avg * sell
            qty -= sell
        state[ticker] = [qty, cost]
    return {t: cost / qty for t, (qty, cost) in state.items() if qty > 0}


def average_cost(user_id: int, ticker: str) -> float | None:
    return average_costs(user_id).get(ticker.upper())


def transactions_for(user_id: int, limit: int | None = 100, offset: int = 0) -> list[dict]:
    sql = """SELECT id, ticker, quantity, unit_price, total_price, side, created_at
             FROM transactions
             WHERE user_id = ?
             ORDER BY id DESC"""
    params: list = [user_id]
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        params.extend([max(1, int(limit)), max(0, int(offset))])
    rows = get_db().execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def execute_trade(user_id: int, ticker: str, quantity: int, side: str) -> dict:
    """Buy or sell whole shares at last adj close. All-or-nothing."""
    ticker = ticker.upper().strip()
    side = side.lower().strip()
    if side not in {"buy", "sell"}:
        raise LedgerError("Choose buy or sell.")
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise InvalidQuantity("Share quantity must be a whole number of at least 1.")
    price = get_last_price(ticker)
    if price is None:
        raise UnknownTicker(f"No last price for {ticker}.")
    total = round(price * quantity, 2)
    db = get_db()
    with immediate_transaction(db):
        if side == "buy":
            cur = db.execute(
                """UPDATE users
                   SET cash_balance = cash_balance - ?
                   WHERE id = ? AND cash_balance >= ?""",
                (total, user_id, total),
            )
            if cur.rowcount != 1:
                raise InsufficientCash(
                    f"Not enough cash to buy {quantity} shares of {ticker} at ${price:,.2f}."
                )
            db.execute(
                """INSERT INTO holdings (user_id, ticker, quantity) VALUES (?, ?, ?)
                   ON CONFLICT(user_id, ticker) DO UPDATE SET
                     quantity = quantity + excluded.quantity""",
                (user_id, ticker, quantity),
            )
        else:
            owned = holding_qty(user_id, ticker)
            if owned < quantity:
                raise InsufficientShares(f"Not enough {ticker} shares to sell {quantity}.")
            if owned == quantity:
                db.execute(
                    "DELETE FROM holdings WHERE user_id = ? AND ticker = ?",
                    (user_id, ticker),
                )
            else:
                db.execute(
                    """UPDATE holdings SET quantity = quantity - ?
                       WHERE user_id = ? AND ticker = ? AND quantity >= ?""",
                    (quantity, user_id, ticker, quantity),
                )
            db.execute(
                "UPDATE users SET cash_balance = cash_balance + ? WHERE id = ?",
                (total, user_id),
            )
        db.execute(
            """INSERT INTO transactions
               (user_id, ticker, quantity, unit_price, total_price, side)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, ticker, quantity, price, total, side),
        )
    return {
        "ticker": ticker,
        "quantity": quantity,
        "side": side,
        "unit_price": price,
        "total_price": total,
    }


def _recent_bars(tickers: list[str]) -> dict[str, dict[int, dict]]:
    if not tickers:
        return {}
    placeholders = ",".join("?" for _ in tickers)
    rows = (
        get_db()
        .execute(
            f"""WITH ranked AS (
              SELECT ticker, closing_date, adj_close_price,
                     ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY closing_date DESC) AS rn
              FROM historic_prices
              WHERE ticker IN ({placeholders})
            )
            SELECT ticker, closing_date, adj_close_price, rn FROM ranked WHERE rn <= 2""",
            tickers,
        )
        .fetchall()
    )
    out: dict[str, dict[int, dict]] = {}
    for row in rows:
        out.setdefault(row["ticker"], {})[int(row["rn"])] = dict(row)
    return out


def _names_for(tickers: list[str]) -> dict[str, str]:
    if not tickers:
        return {}
    placeholders = ",".join("?" for _ in tickers)
    rows = (
        get_db()
        .execute(f"SELECT ticker, name FROM symbols WHERE ticker IN ({placeholders})", tickers)
        .fetchall()
    )
    return {r["ticker"]: r["name"] for r in rows}


def marked_positions(user_id: int) -> list[dict]:
    rows = holdings(user_id)
    tickers = [r["ticker"] for r in rows]
    bars = _recent_bars(tickers)
    names = _names_for(tickers)
    costs = average_costs(user_id)
    positions = []
    for row in rows:
        ticker = row["ticker"]
        qty = int(row["quantity"])
        last = bars.get(ticker, {}).get(1)
        prev = bars.get(ticker, {}).get(2)
        last_px = float(last["adj_close_price"]) if last else None
        prev_px = float(prev["adj_close_price"]) if prev else last_px
        market_value = round(last_px * qty, 2) if last_px is not None else 0.0
        avg = costs.get(ticker)
        cost = round(avg * qty, 2) if avg is not None else None
        unrealized = round(market_value - cost, 2) if cost is not None else None
        day_pnl = (
            round((last_px - prev_px) * qty, 2)
            if last_px is not None and prev_px is not None
            else 0.0
        )
        positions.append(
            {
                "ticker": ticker,
                "name": names.get(ticker, ticker),
                "quantity": qty,
                "last": last_px,
                "previous": prev_px,
                "market_value": market_value,
                "avg_cost": avg,
                "cost": cost,
                "unrealized": unrealized,
                "day_pnl": day_pnl,
                "as_of": last["closing_date"] if last else None,
            }
        )
    return positions


def account_snapshot(user_id: int, starting_cash: float) -> dict:
    cash = cash_balance(user_id)
    positions = marked_positions(user_id)
    invested = sum(p["market_value"] for p in positions)
    equity = cash + invested
    total_pnl = equity - starting_cash
    day_pnl = sum(p["day_pnl"] for p in positions)
    return {
        "cash": cash,
        "invested": invested,
        "equity": equity,
        "total_pnl": total_pnl,
        "total_pnl_pct": total_pnl / starting_cash if starting_cash else 0.0,
        "day_pnl": day_pnl,
        "positions": positions,
        "starting_cash": starting_cash,
    }


def system_holdings() -> list[dict]:
    """Aggregate shares across users. Does not join the journal."""
    rows = (
        get_db()
        .execute(
            """SELECT h.ticker, COALESCE(s.name, h.ticker) AS name, SUM(h.quantity) AS shares
           FROM holdings h
           LEFT JOIN symbols s ON s.ticker = h.ticker
           GROUP BY h.ticker
           ORDER BY h.ticker"""
        )
        .fetchall()
    )
    bars = _recent_bars([r["ticker"] for r in rows])
    out = []
    for row in rows:
        ticker = row["ticker"]
        last_bar = bars.get(ticker, {}).get(1)
        last = float(last_bar["adj_close_price"]) if last_bar else None
        out.append(
            {
                "ticker": ticker,
                "name": row["name"],
                "shares": int(row["shares"]),
                "last": last,
                "market_value": round((last or 0) * int(row["shares"]), 2),
            }
        )
    return out


def tape_for_day(day_iso: str) -> list[dict]:
    day = date.fromisoformat(day_iso)
    next_day = day + timedelta(days=1)
    rows = (
        get_db()
        .execute(
            """SELECT t.ticker,
                  COALESCE(s.name, t.ticker) AS name,
                  SUM(CASE WHEN t.side = 'buy' THEN t.quantity ELSE 0 END) AS shares_bought,
                  SUM(CASE WHEN t.side = 'sell' THEN t.quantity ELSE 0 END) AS shares_sold
           FROM transactions t
           LEFT JOIN symbols s ON s.ticker = t.ticker
           WHERE t.created_at >= ? AND t.created_at < ?
           GROUP BY t.ticker
           ORDER BY t.ticker""",
            (f"{day.isoformat()} 00:00:00", f"{next_day.isoformat()} 00:00:00"),
        )
        .fetchall()
    )
    return [
        {
            "ticker": r["ticker"],
            "name": r["name"],
            "shares_bought": int(r["shares_bought"] or 0),
            "shares_sold": int(r["shares_sold"] or 0),
        }
        for r in rows
    ]


def list_users() -> list[dict]:
    rows = (
        get_db()
        .execute(
            """SELECT id, username, first_name, last_name, email, cash_balance, role, created_at
           FROM users
           ORDER BY username"""
        )
        .fetchall()
    )
    return [dict(r) for r in rows]


def unique_held_tickers() -> list[str]:
    rows = get_db().execute("SELECT DISTINCT ticker FROM holdings ORDER BY ticker").fetchall()
    return [r["ticker"] for r in rows]
