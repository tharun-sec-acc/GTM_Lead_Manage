from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.commerce.money import minor_units, money


@pytest.mark.parametrize("value, expected", [(0.29, 29), ("0.01", 1), (Decimal("123456.70"), 12345670)])
def test_exact_paise(value, expected):
    assert minor_units(value, "INR") == expected


@pytest.mark.parametrize("value", ["1.005", "-1", 0, "NaN", "Infinity", "invalid"])
def test_reject_invalid_amount(value):
    with pytest.raises(HTTPException) as exc:
        minor_units(value, "INR")
    assert exc.value.status_code == 422


def test_currency_scale_and_line_rounding():
    assert minor_units("100", "JPY") == 100
    assert minor_units("12.345", "KWD") == 12345
    assert money("1.005", "USD", calculated=True) == Decimal("1.01")
    for currency in ("JPY", "ZZZ"):
        with pytest.raises(HTTPException):
            minor_units("1.01", currency)
