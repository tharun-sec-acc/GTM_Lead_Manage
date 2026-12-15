"""Decimal calculations at the invoice, quote and checkout boundaries."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import HTTPException

# Supported application currencies. Do not guess the scale of unknown codes.
SCALES = {
    **dict.fromkeys("INR USD EUR GBP AUD CAD NZD HKD SGD AED SAR CNY CHF ZAR BRL MXN PHP MYR THB IDR PKR BDT NOK SEK DKK PLN TRY ILS EGP".split(), 2),
    **dict.fromkeys("JPY KRW VND CLP".split(), 0),
    **dict.fromkeys("BHD KWD OMR JOD TND".split(), 3),
}


def money(amount, currency: str, *, calculated=False) -> Decimal:
    scale = SCALES.get(currency.upper())
    if scale is None:
        raise HTTPException(422, "Unsupported currency.")
    try:
        value = Decimal(str(amount))
        if value.is_finite() and 0 <= value < 10**(15 - scale):
            rounded = value.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)
            if calculated or rounded == value:
                return rounded
    except InvalidOperation:
        pass
    raise HTTPException(422, "Invalid amount or currency precision.")


def minor_units(amount, currency: str) -> int:
    value = money(amount, currency)
    if value == 0:
        raise HTTPException(422, "Payment must be positive.")
    return int(value.scaleb(SCALES[currency.upper()]))
