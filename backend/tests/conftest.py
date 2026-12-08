"""Shared test defaults.

Legacy suites register accounts and sign in immediately, so they keep the
pre-verification behaviour unless a test opts in by turning the flag back on.
Outbound mail is always disabled inside tests so no SMTP traffic is produced.
"""

import pytest

from app.config import settings


@pytest.fixture(autouse=True)
def auth_test_defaults(monkeypatch):
    monkeypatch.setattr(settings, "email_verification_enforced", False)
    monkeypatch.setattr(settings, "mail_send_enabled", False)
    # Legacy suites exercise data APIs without signing in; keep the opt-in
    # anonymous fallback on for tests only. Security tests turn it back off.
    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", True)
    # Suites hammer the auth endpoints from one fake client address; throttling
    # would make results depend on the order they ran in. The rate-limit test
    # opts back in explicitly.
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    yield
