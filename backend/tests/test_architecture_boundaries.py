"""Protect caller-owned transactions at the event/automation boundary."""
import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize("path, functions", [
    ("events/service.py", {"record_event"}),
    ("automation/service.py", {"advance_local_execution", "enroll_customer_event", "resume_due_execution"}),
])
def test_event_services_leave_transactions_to_the_caller(path, functions):
    tree = ast.parse((APP / path).read_text(encoding="utf8"))
    found = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name in functions:
        for call in ast.walk(found[name]):
            if isinstance(call, ast.Call):
                target = ast.unparse(call.func).split(".")[-1]
                assert target not in {"commit", "rollback", "delay", "apply_async", "start_execution"}, (
                    f"{path}:{call.lineno} breaks the event transaction"
                )


def test_delivery_does_not_import_routes_or_provider_adapters():
    tree = ast.parse((APP / "events/delivery.py").read_text(encoding="utf8"))
    allowed = {"app.database", "app.tenancy", "app.events.models", "app.automation.service"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0
            if node.module.startswith("app."):
                assert node.module in allowed
        if isinstance(node, ast.Import):
            assert not any(alias.name.startswith("app.") for alias in node.names)
