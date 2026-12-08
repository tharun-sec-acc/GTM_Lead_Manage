"""Shared test defaults.

Legacy suites register accounts and sign in immediately, so they keep the
pre-verification behaviour unless a test opts in by turning the flag back on.
Outbound mail is always disabled inside tests so no SMTP traffic is produced.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.config import settings

_QUALITY_REPORT_FILE = Path(__file__).resolve().parents[1] / "quality_test_results.json"
_SESSION_OUTCOMES: dict[str, str] = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call":
        _SESSION_OUTCOMES[item.nodeid] = "passed" if rep.passed else ("failed" if rep.failed else "skipped")


def pytest_sessionfinish(session, exitstatus):
    if not _SESSION_OUTCOMES:
        return
    existing = {}
    if _QUALITY_REPORT_FILE.exists():
        try:
            existing = json.loads(_QUALITY_REPORT_FILE.read_text(encoding="utf-8")).get("tests", {})
        except Exception:
            existing = {}
    existing.update(_SESSION_OUTCOMES)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "exitstatus": exitstatus,
        "tests": existing,
    }
    try:
        _QUALITY_REPORT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass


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
