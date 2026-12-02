from decimal import Decimal

import pytest

from bigbucks.money import (
    QuantityError,
    average_cost_cents,
    decimal_to_cents,
    micros_to_str,
    notional_cents,
    parse_quantity,
    proportional_cents,
    quantity_for_amount,
)


def test_parse_quantity_exact():
    assert parse_quantity("1.5") == 1_500_000
    assert parse_quantity(Decimal("0.000001")) == 1
    assert parse_quantity(3) == 3_000_000
    assert parse_quantity(0.1) == 100_000


@pytest.mark.parametrize("raw", ["0", "-1", "1.0000001", "abc", "", None, True, "NaN", "1000001"])
def test_parse_quantity_rejects(raw):
    with pytest.raises(QuantityError):
        parse_quantity(raw)


def test_notional_rounds_half_up():
    assert notional_cents(1_500_000, 333) == 500  # 499.5 -> 500
    assert notional_cents(1, 1) == 0


def test_dollar_quantity_never_exceeds_amount():
    qty = quantity_for_amount(100_00, 333_33)
    assert notional_cents(qty, 333_33) <= 100_00
    assert notional_cents(qty + 1, 333_33) >= 100_00


def test_cost_basis_helpers():
    assert proportional_cents(1000, 1, 3) == 333
    assert proportional_cents(1000, 3, 3) == 1000
    assert average_cost_cents(1000, 3_000_000) == 333
    assert decimal_to_cents("123.455") == 12346
    assert decimal_to_cents(0.1 + 0.2) == 30
    assert micros_to_str(1_250_000) == "1.25"
