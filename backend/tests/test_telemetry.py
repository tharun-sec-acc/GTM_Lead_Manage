"""Tests for OpenTelemetry enablement logic (app.telemetry)."""

import os

from app import telemetry


def test_telemetry_disabled_by_default(monkeypatch):
    monkeypatch.delenv("OTEL_ENABLED", raising=False)
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    # Container/CI env may set OTEL_ENABLED=true — force the setting off too.
    monkeypatch.setattr(telemetry.settings, "otel_enabled", False)
    assert telemetry.telemetry_enabled() is False


def test_otel_enabled_env_enables(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "true")
    assert telemetry.telemetry_enabled() is True


def test_otel_endpoint_implies_enabled(monkeypatch):
    monkeypatch.delenv("OTEL_ENABLED", raising=False)
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318")
    assert telemetry.telemetry_enabled() is True


def test_otel_sdk_disabled_wins(monkeypatch):
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    monkeypatch.setenv("OTEL_ENABLED", "true")
    assert telemetry.telemetry_enabled() is False
