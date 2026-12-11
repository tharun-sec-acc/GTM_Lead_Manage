"""InsightPilots observability package.

Shared instrumentation layer built on top of ``app.telemetry`` (the OTel
SDK bootstrap). Everything here is safe to call when telemetry is disabled —
spans become no-ops and metric instruments record nothing.

Layers:
- ``metrics``   — pre-built ``insightpilots.*`` instruments (bounded labels only)
- ``spans``     — business-span helpers with attribute sanitization
- ``redaction`` — sensitive-key denylist applied to span/log attributes
- ``coverage``  — telemetry coverage registry for tests and docs
"""
