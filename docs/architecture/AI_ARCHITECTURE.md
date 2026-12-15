# AI routing

app/ai/service.py resolves the active tenant credential before platform defaults. Tenant-specified HTTP endpoints require HTTPS and the shared URL validator. Missing tenant keys fail before the request. A failed tenant provider no longer automatically transmits data to the platform fallback. Platform provider fallback remains available.

The provider service records request and token telemetry when available. This does not enforce a cost budget. Per-organization budgets, prompt versions, quality evaluation and review of direct provider callers remain open.
