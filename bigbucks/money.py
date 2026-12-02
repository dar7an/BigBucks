"""Exact money and quantity arithmetic.

Money is integer cents. Quantity is integer micro-shares (1 share = 1,000,000).
Floats never enter the ledger; provider prices are converted through Decimal.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MICROS_PER_SHARE = 1_000_000
MAX_ORDER_SHARES = 1_000_000
MAX_ORDER_MICROS = MAX_ORDER_SHARES * MICROS_PER_SHARE
MAX_ORDER_CENTS = 10_000_000_00
MIN_STARTING_CASH_CENTS = 1_000_00
MAX_STARTING_CASH_CENTS = 10_000_000_00
_CENT = Decimal("0.01")


class QuantityError(ValueError):
    pass


def _round_div(numerator: int, denominator: int) -> int:
    """Integer division rounding half away from zero (values here are non-negative)."""
    if denominator <= 0:
        raise ZeroDivisionError("denominator must be positive")
    return (2 * numerator + denominator) // (2 * denominator)


def notional_cents(quantity_micros: int, price_cents: int) -> int:
    """Displayed value of a quantity at a per-share price, rounded half-up to the cent."""
    return _round_div(quantity_micros * price_cents, MICROS_PER_SHARE)


def buy_notional_cents(quantity_micros: int, price_cents: int) -> int:
    """Cash charged for a buy, rounded up so a fill never undercharges."""
    return -((-quantity_micros * price_cents) // MICROS_PER_SHARE)


def sell_notional_cents(quantity_micros: int, price_cents: int) -> int:
    """Cash credited for a sell, rounded down so a fill never overpays."""
    return quantity_micros * price_cents // MICROS_PER_SHARE


def quantity_for_amount(amount_cents: int, price_cents: int) -> int:
    """Largest micro-share quantity whose exact cost does not exceed the amount."""
    return amount_cents * MICROS_PER_SHARE // price_cents


def proportional_cents(total_cents: int, part: int, whole: int) -> int:
    """total * part / whole, rounded half-up. Used to release cost basis on sells."""
    if part >= whole:
        return total_cents
    return _round_div(total_cents * part, whole)


def average_cost_cents(cost_cents: int, quantity_micros: int) -> int:
    return _round_div(cost_cents * MICROS_PER_SHARE, quantity_micros)


def decimal_to_cents(value: Decimal | str | int | float) -> int:
    """Convert a provider price to cents. Floats are routed through repr to avoid binary noise."""
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"Not a number: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Not a finite number: {value!r}")
    return int((dec / _CENT).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def parse_quantity(raw: object) -> int:
    """Parse a share quantity (string, int, or Decimal) into micro-shares."""
    if isinstance(raw, bool) or raw is None:
        raise QuantityError("Enter a number of shares.")
    if isinstance(raw, float):
        raw = repr(raw)
    if isinstance(raw, int | Decimal):
        text = str(raw)
    elif isinstance(raw, str):
        text = raw.strip()
    else:
        raise QuantityError("Enter a number of shares.")
    if not text or not text.isascii():
        raise QuantityError("Enter a number of shares.")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise QuantityError("Enter a number of shares.") from exc
    if not dec.is_finite() or dec <= 0:
        raise QuantityError("Share quantity must be greater than zero.")
    exponent = dec.normalize().as_tuple().exponent
    if isinstance(exponent, int) and exponent < -6:
        raise QuantityError("Share quantity supports at most 6 decimal places.")
    micros = int(dec * MICROS_PER_SHARE)
    if micros > MAX_ORDER_MICROS:
        raise QuantityError(f"Orders are limited to {MAX_ORDER_SHARES:,} shares.")
    return micros


def micros_to_str(quantity_micros: int) -> str:
    sign = "-" if quantity_micros < 0 else ""
    whole, frac = divmod(abs(quantity_micros), MICROS_PER_SHARE)
    if not frac:
        return f"{sign}{whole}"
    return f"{sign}{whole}.{frac:06d}".rstrip("0")


def cents_to_str(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"
