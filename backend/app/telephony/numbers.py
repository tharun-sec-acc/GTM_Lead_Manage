"""E.164 phone-number normalization, validation and classification.

Uses the maintained ``phonenumbers`` (libphonenumber) metadata rather than
hand-rolled prefix tables. All functions are pure and safe to call in hot
paths — parsing is microseconds and metadata is process-cached.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat, PhoneNumberType

# Digits-only fallback for inputs like "+1 (555) 010-2233" or "001-555-0100".
_NON_DIGIT = re.compile(r"\D+")


def normalize_e164(raw: str | None, default_region: str | None = None) -> str:
    """Return a canonical E.164 string (e.g. ``+15550102233``).

    Raises ``ValueError`` when the input cannot be parsed into a plausible
    subscriber number. ``default_region`` is a libphonenumber region code
    (e.g. ``"US"``) used when the input has no ``+`` prefix.
    """
    if not raw or not raw.strip():
        raise ValueError("Phone number is empty.")
    text = raw.strip()
    try:
        parsed = phonenumbers.parse(text, default_region)
    except NumberParseException as exc:
        raise ValueError(f"Invalid phone number: {exc}") from exc
    if not phonenumbers.is_possible_number(parsed):
        raise ValueError("Phone number is not a possible number.")
    e164 = phonenumbers.format_number(parsed, PhoneNumberFormat.E164)
    return e164


def validate_e164(raw: str) -> str:
    """Strict E.164 check for values already expected to be normalized."""
    if not re.fullmatch(r"\+[1-9]\d{6,14}", raw or ""):
        raise ValueError("Number is not valid E.164.")
    return raw


def is_valid_number(raw: str | None, default_region: str | None = None) -> bool:
    try:
        normalize_e164(raw, default_region)
        return True
    except ValueError:
        return False


@dataclass(frozen=True)
class NumberInfo:
    e164: str
    country_code: str          # ISO-3166 alpha-2, "" when unknown
    country_calling_code: str  # e.g. "1", "44"
    number_type: str           # mobile | fixed_line | fixed_line_or_mobile | ...
    is_valid: bool


def inspect_number(raw: str | None, default_region: str | None = None) -> NumberInfo:
    """Normalize + classify. ``is_valid`` uses full libphonenumber validity."""
    try:
        e164 = normalize_e164(raw, default_region)
    except ValueError:
        return NumberInfo(
            e164=(raw or "").strip(), country_code="", country_calling_code="",
            number_type="unknown", is_valid=False,
        )
    try:
        parsed = phonenumbers.parse(e164, None)
    except NumberParseException:
        parsed = None
    country = phonenumbers.region_code_for_number(parsed) if parsed else ""
    calling_code = ""
    if parsed is not None:
        cc = parsed.country_code
        calling_code = f"+{cc}" if cc else ""
    ntype = PhoneNumberType.to_string(
        phonenumbers.number_type(parsed)
    ).lower() if parsed is not None else "unknown"
    type_map = {
        "mobile": "mobile",
        "fixed_line": "landline",
        "fixed_line_or_mobile": "fixed_line_or_mobile",
        "toll_free": "toll_free",
        "premium_rate": "premium_rate",
        "voip": "voip",
        "personal_number": "personal",
        "pager": "pager",
        "uan": "uan",
        "voicemail": "voicemail",
        "unknown": "unknown",
    }
    return NumberInfo(
        e164=e164,
        country_code=country or "",
        country_calling_code=calling_code,
        number_type=type_map.get(ntype, ntype),
        is_valid=bool(parsed is not None and phonenumbers.is_possible_number(parsed)),
    )


def destination_prefix(e164: str) -> str:
    """Calling-code prefix used for destination policy checks (e.g. ``+1``, ``+44``)."""
    text = e164 if e164.startswith("+") else "+" + _NON_DIGIT.sub("", e164)
    try:
        parsed = phonenumbers.parse(text, None)
    except NumberParseException:
        return ""
    cc = parsed.country_code
    return f"+{cc}" if cc else ""


def same_number(a: str | None, b: str | None) -> bool:
    """Compare two numbers by normalized E.164, tolerant of formatting."""
    try:
        return bool(a and b) and normalize_e164(a) == normalize_e164(b)
    except ValueError:
        return False
