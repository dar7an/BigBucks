"""Append-only paper-trading ledger, order execution, and portfolio read models."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_session, require_clean_session
from .market import MarketDataError
from .market.service import Quote, get_bars, get_quote
from .models import Instrument, LedgerEntry, Position, User
from .money import (
    MAX_ORDER_CENTS,
    average_cost_cents,
    buy_notional_cents,
    micros_to_str,
    notional_cents,
    proportional_cents,
    quantity_for_amount,
    sell_notional_cents,
)

IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9_.:\-]{8,64}$")
BENCHMARK = "SPY"


class LedgerError(Exception):
    code = "order_rejected"
    status = 422


class InsufficientCash(LedgerError):
    code = "insufficient_cash"


class InsufficientShares(LedgerError):
    code = "insufficient_shares"


class InvalidOrder(LedgerError):
    code = "invalid_order"
    status = 400


class IdempotencyConflict(LedgerError):
    code = "idempotency_conflict"
    status = 409


class CorporateActionFrozen(LedgerError):
    code = "corporate_action_frozen"
    status = 409


@dataclass(frozen=True)
class OrderRequest:
    ticker: str
    side: str  # buy | sell
    mode: str  # shares | dollars
    quantity_micros: int | None
    amount_cents: int | None
    idempotency_key: str
    reviewed_price_cents: int = 0
    reviewed_as_of: datetime | None = None

    def matches(self, entry: LedgerEntry) -> bool:
        if entry.ticker != self.ticker or entry.kind != self.side or entry.order_mode != self.mode:
            return False
        if self.reviewed_price_cents and entry.price_cents != self.reviewed_price_cents:
            return False
        if self.reviewed_as_of is not None and entry.quote_as_of != self.reviewed_as_of:
            return False
        if self.mode == "shares":
            return entry.quantity_micros == self.quantity_micros
        return entry.requested_amount_cents == self.amount_cents


def deposit(session: Session, user: User, amount_cents: int) -> LedgerEntry:
    user.cash_cents += amount_cents
    entry = LedgerEntry(
        user_id=user.id,
        epoch=user.portfolio_epoch,
        kind="deposit",
        cash_delta_cents=amount_cents,
        cash_after_cents=user.cash_cents,
        cost_basis_delta_cents=0,
    )
    session.add(entry)
    return entry


def find_idempotent(user_id: int, key: str) -> LedgerEntry | None:
    return get_session().scalar(
        select(LedgerEntry).where(
            LedgerEntry.user_id == user_id, LedgerEntry.idempotency_key == key
        )
    )


def _lock_user(session: Session, user_id: int) -> User:
    user = session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise LedgerError("Account not found.")
    return user


def place_order(user_id: int, order: OrderRequest, quote: Quote) -> tuple[LedgerEntry, bool]:
    """Fill an order at the quote price. Returns (entry, replayed).

    Cash, the ledger row, and the position change commit in one transaction.
    """
    session = get_session()
    require_clean_session(session, "place_order")
    try:
        user = _lock_user(session, user_id)
        existing = find_idempotent(user_id, order.idempotency_key)
        if existing is not None:
            session.rollback()
            if not order.matches(existing):
                raise IdempotencyConflict(
                    "This idempotency key was already used for a different order."
                )
            return existing, True
        entry = _fill(session, user, order, quote)
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = find_idempotent(user_id, order.idempotency_key)
        if existing is None:
            raise
        if not order.matches(existing):
            raise IdempotencyConflict(
                "This idempotency key was already used for a different order."
            ) from None
        return existing, True
    except BaseException:
        session.rollback()
        raise
    return entry, False


def _fill(session: Session, user: User, order: OrderRequest, quote: Quote) -> LedgerEntry:
    price = quote.price_cents
    if price <= 0:
        raise InvalidOrder("No valid price for this ticker.")
    position = session.scalar(
        select(Position)
        .where(Position.user_id == user.id, Position.ticker == order.ticker)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if position is not None and corporate_action_affected(position):
        raise CorporateActionFrozen(
            "A possible stock split or reverse split was detected for this position. "
            "Trading is frozen because corporate-action adjustments are not modeled."
        )
    if order.mode == "shares":
        assert order.quantity_micros is not None
        qty = order.quantity_micros
    else:
        assert order.amount_cents is not None
        qty = quantity_for_amount(order.amount_cents, price)
        if qty <= 0:
            raise InvalidOrder("That amount is too small to buy any fraction of a share.")
    notional = (
        buy_notional_cents(qty, price) if order.side == "buy" else sell_notional_cents(qty, price)
    )
    if notional <= 0:
        raise InvalidOrder("Order value must be at least $0.01.")
    if notional > MAX_ORDER_CENTS:
        raise InvalidOrder("Orders are limited to $10,000,000.")

    realized: int | None = None
    if order.side == "buy":
        if notional > user.cash_cents:
            raise InsufficientCash("Not enough cash for this order.")
        user.cash_cents -= notional
        cash_delta, basis_delta = -notional, notional
        if position is None:
            session.add(
                Position(
                    user_id=user.id, ticker=order.ticker, quantity_micros=qty, cost_cents=notional
                )
            )
        else:
            position.quantity_micros += qty
            position.cost_cents += notional
    else:
        held = position.quantity_micros if position else 0
        if position is None or qty > held:
            raise InsufficientShares(f"You hold {micros_to_str(held)} shares of {order.ticker}.")
        released = proportional_cents(position.cost_cents, qty, held)
        realized = notional - released
        user.cash_cents += notional
        cash_delta, basis_delta = notional, -released
        if qty == held:
            session.delete(position)
        else:
            position.quantity_micros -= qty
            position.cost_cents -= released
    entry = LedgerEntry(
        user_id=user.id,
        epoch=user.portfolio_epoch,
        kind=order.side,
        ticker=order.ticker,
        quantity_micros=qty,
        price_cents=price,
        cash_delta_cents=cash_delta,
        cash_after_cents=user.cash_cents,
        cost_basis_delta_cents=basis_delta,
        realized_pnl_cents=realized,
        order_mode=order.mode,
        requested_amount_cents=order.amount_cents,
        idempotency_key=order.idempotency_key,
        quote_source=quote.source,
        quote_as_of=quote.as_of,
    )
    session.add(entry)
    session.flush()
    return entry


def entry_json(entry: LedgerEntry, names: dict[str, str | None] | None = None) -> dict[str, Any]:
    return {
        "id": entry.id,
        "kind": entry.kind,
        "ticker": entry.ticker,
        "name": (names or {}).get(entry.ticker or ""),
        "quantity": micros_to_str(entry.quantity_micros) if entry.quantity_micros else None,
        "quantity_micros": entry.quantity_micros,
        "price_cents": entry.price_cents,
        "amount_cents": abs(entry.cash_delta_cents),
        "cash_delta_cents": entry.cash_delta_cents,
        "cash_after_cents": entry.cash_after_cents,
        "realized_pnl_cents": entry.realized_pnl_cents,
        "order_mode": entry.order_mode,
        "requested_amount_cents": entry.requested_amount_cents,
        "quote_source": entry.quote_source,
        "quote_as_of": entry.quote_as_of.isoformat() if entry.quote_as_of else None,
        "created_at": entry.created_at.isoformat(),
    }


def instrument_names(tickers: set[str]) -> dict[str, str | None]:
    if not tickers:
        return {}
    rows = get_session().execute(
        select(Instrument.ticker, Instrument.name).where(Instrument.ticker.in_(tickers))
    )
    return {t: n for t, n in rows}


def activity(user: User, page: int, page_size: int = 50, entry_type: str = "all") -> dict[str, Any]:
    session = get_session()
    base = select(LedgerEntry).where(
        LedgerEntry.user_id == user.id, LedgerEntry.epoch == user.portfolio_epoch
    )
    if entry_type != "all":
        base = base.where(LedgerEntry.kind == entry_type)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = list(
        session.scalars(
            base.order_by(LedgerEntry.id.desc()).limit(page_size).offset((page - 1) * page_size)
        )
    )
    names = instrument_names({r.ticker for r in rows if r.ticker})
    return {
        "entries": [entry_json(r, names) for r in rows],
        "page": page,
        "page_size": page_size,
        "total": total,
        "has_next": page * page_size < total,
        "has_previous": page > 1,
    }


def all_entries(user: User, epoch_only: bool = True) -> list[LedgerEntry]:
    return list(iter_entries(user, epoch_only))


def iter_entries(user: User, epoch_only: bool = True):
    stmt = select(LedgerEntry).where(LedgerEntry.user_id == user.id)
    if epoch_only:
        stmt = stmt.where(LedgerEntry.epoch == user.portfolio_epoch)
    yield from get_session().scalars(
        stmt.order_by(LedgerEntry.id).execution_options(yield_per=1000)
    )


def entry_count(user: User, epoch_only: bool = True) -> int:
    stmt = select(func.count()).select_from(LedgerEntry).where(LedgerEntry.user_id == user.id)
    if epoch_only:
        stmt = stmt.where(LedgerEntry.epoch == user.portfolio_epoch)
    return get_session().scalar(stmt) or 0


def corporate_action_affected(position: Position) -> bool:
    instrument = get_session().get(Instrument, position.ticker)
    event_date = instrument.corporate_action_event_date if instrument else None
    return event_date is not None and position.opened_at.date() <= event_date


def positions(user_id: int) -> list[Position]:
    return list(
        get_session().scalars(
            select(Position).where(Position.user_id == user_id).order_by(Position.ticker)
        )
    )


def _today_flows(user: User, ticker: str, since: datetime) -> tuple[int, int, int, int]:
    """(bought_micros, sold_micros, buy_cents, sell_cents) since the start of the quote's session day."""
    rows = get_session().execute(
        select(LedgerEntry.kind, LedgerEntry.quantity_micros, LedgerEntry.cash_delta_cents).where(
            LedgerEntry.user_id == user.id,
            LedgerEntry.epoch == user.portfolio_epoch,
            LedgerEntry.ticker == ticker,
            LedgerEntry.created_at >= since,
        )
    )
    bought = sold = buy_cents = sell_cents = 0
    for kind, qty, cash in rows:
        if kind == "buy":
            bought += qty or 0
            buy_cents += -cash
        elif kind == "sell":
            sold += qty or 0
            sell_cents += cash
    return bought, sold, buy_cents, sell_cents


def position_json(user: User, position: Position, quote: Quote | None) -> dict[str, Any]:
    qty = position.quantity_micros
    cost = position.cost_cents
    names = instrument_names({position.ticker})
    frozen = corporate_action_affected(position)
    if frozen:
        quote = None
    if quote is None:
        value, day_pnl, unrealized = cost, 0, None
    else:
        value = notional_cents(qty, quote.price_cents)
        unrealized = value - cost
        day_pnl = 0
        if quote.previous_close_cents is not None:
            since = datetime.combine(quote.as_of.astimezone(UTC).date(), time.min, UTC)
            bought, sold, buy_cents, sell_cents = _today_flows(user, position.ticker, since)
            start_qty = qty - bought + sold
            day_pnl = (
                value
                - notional_cents(start_qty, quote.previous_close_cents)
                - buy_cents
                + sell_cents
            )
    return {
        "ticker": position.ticker,
        "name": names.get(position.ticker),
        "quantity": micros_to_str(qty),
        "quantity_micros": qty,
        "price_cents": quote.price_cents if quote else None,
        "previous_close_cents": quote.previous_close_cents if quote else None,
        "market_value_cents": value,
        "cost_cents": cost,
        "avg_cost_cents": average_cost_cents(cost, qty),
        "unrealized_pnl_cents": unrealized,
        "day_pnl_cents": day_pnl,
        "price_as_of": quote.as_of.isoformat() if quote else None,
        "price_source": quote.source if quote else None,
        "stale": quote.stale if quote else True,
        "corporate_action_frozen": frozen,
    }


def _safe_quote(ticker: str) -> Quote | None:
    try:
        return get_quote(ticker)
    except MarketDataError:
        return None


def portfolio(user: User) -> dict[str, Any]:
    rows = [position_json(user, p, _safe_quote(p.ticker)) for p in positions(user.id)]
    invested = sum(r["market_value_cents"] for r in rows)
    cost = sum(r["cost_cents"] for r in rows)
    equity = user.cash_cents + invested
    total_pnl = equity - user.starting_cash_cents
    for r in rows:
        r["weight_pct"] = round(r["market_value_cents"] / invested * 100, 4) if invested else 0.0
    return {
        "cash_cents": user.cash_cents,
        "invested_cents": invested,
        "cost_basis_cents": cost,
        "equity_cents": equity,
        "starting_cash_cents": user.starting_cash_cents,
        "total_pnl_cents": total_pnl,
        "total_pnl_pct": round(total_pnl / user.starting_cash_cents * 100, 4),
        "unrealized_pnl_cents": invested - cost,
        "day_pnl_cents": sum(r["day_pnl_cents"] for r in rows),
        "positions": rows,
        "stale": any(r["stale"] for r in rows),
    }


def reset_portfolio(user_id: int, starting_cash_cents: int) -> User:
    """Start a new portfolio epoch. History rows stay; the new epoch starts with one deposit."""
    session = get_session()
    require_clean_session(session, "reset_portfolio")
    try:
        user = _lock_user(session, user_id)
        session.execute(delete(Position).where(Position.user_id == user.id))
        user.portfolio_epoch += 1
        user.cash_cents = 0
        user.starting_cash_cents = starting_cash_cents
        deposit(session, user, starting_cash_cents)
        session.commit()
    except BaseException:
        session.rollback()
        raise
    return user


RANGES = {"1m": 30, "3m": 91, "1y": 365}


def history(user: User, range_key: str) -> dict[str, Any]:
    """Daily equity reconstructed by replaying the ledger over cached EOD closes."""
    entries = all_entries(user)
    today = datetime.now(UTC).date()
    epoch_start = entries[0].created_at.date() if entries else today
    start = (
        epoch_start
        if range_key == "all"
        else max(epoch_start, today - timedelta(days=RANGES[range_key]))
    )
    tickers = sorted({e.ticker for e in entries if e.ticker})
    lookback = start - timedelta(days=10)
    closes: dict[str, dict[date, int]] = {}
    stale = False
    for ticker in tickers:
        try:
            series = get_bars(ticker, lookback)
        except MarketDataError:
            stale = True
            closes[ticker] = {}
            continue
        stale = stale or series.stale
        closes[ticker] = {b.date: b.close_cents for b in series.bars}
    benchmark: dict[date, int] = {}
    try:
        spy = get_bars(BENCHMARK, lookback)
        benchmark = {b.date: b.adj_close_cents for b in spy.bars}
        stale = stale or spy.stale
    except MarketDataError:
        stale = True

    calendar = sorted(d for d in benchmark if start <= d <= today)
    if not calendar:
        calendar = sorted({d for c in closes.values() for d in c if start <= d <= today})
    if not calendar or calendar[-1] < start:
        calendar = [
            d
            for d in (start + timedelta(days=i) for i in range((today - start).days + 1))
            if d.weekday() < 5
        ] or [today]

    cash = 0
    qty: dict[str, int] = {}
    last_close: dict[str, int] = {}
    fill_price: dict[str, int] = {}
    idx = 0
    points: list[dict[str, Any]] = []
    close_iter_state = {t: sorted(c.items()) for t, c in closes.items()}
    pointers = dict.fromkeys(tickers, 0)
    bench_items = sorted(benchmark.items())
    bench_ptr = 0
    last_bench: int | None = None
    base_equity: int | None = None
    base_bench: int | None = None
    for day in calendar:
        while idx < len(entries) and entries[idx].created_at.date() <= day:
            e = entries[idx]
            cash = e.cash_after_cents
            if e.ticker and e.quantity_micros:
                sign = 1 if e.kind == "buy" else -1
                qty[e.ticker] = qty.get(e.ticker, 0) + sign * e.quantity_micros
                fill_price[e.ticker] = e.price_cents or 0
            idx += 1
        for t in tickers:
            items = close_iter_state[t]
            while pointers[t] < len(items) and items[pointers[t]][0] <= day:
                last_close[t] = items[pointers[t]][1]
                pointers[t] += 1
        while bench_ptr < len(bench_items) and bench_items[bench_ptr][0] <= day:
            last_bench = bench_items[bench_ptr][1]
            bench_ptr += 1
        equity = cash + sum(
            notional_cents(q, last_close.get(t) or fill_price.get(t, 0))
            for t, q in qty.items()
            if q
        )
        if base_equity is None:
            base_equity, base_bench = equity, last_bench
        bench_value = base_equity * last_bench // base_bench if last_bench and base_bench else None
        points.append(
            {"date": day.isoformat(), "equity_cents": equity, "benchmark_cents": bench_value}
        )

    start_equity: int = points[0]["equity_cents"] if points else user.starting_cash_cents
    end_equity: int = points[-1]["equity_cents"] if points else user.cash_cents
    end_bench: int | None = points[-1]["benchmark_cents"] if points else None
    return {
        "range": range_key,
        "benchmark": BENCHMARK,
        "points": points,
        "start_equity_cents": start_equity,
        "end_equity_cents": end_equity,
        "return_pct": round((end_equity - start_equity) / start_equity * 100, 4)
        if start_equity
        else 0.0,
        "benchmark_return_pct": (
            round((end_bench - start_equity) / start_equity * 100, 4)
            if end_bench and start_equity
            else None
        ),
        "stale": stale,
        "method": "ledger replay over end-of-day closes",
    }


def market_position(user: User, ticker: str, quote: Quote | None) -> dict[str, Any] | None:
    position = get_session().get(Position, (user.id, ticker))
    return position_json(user, position, quote) if position else None
