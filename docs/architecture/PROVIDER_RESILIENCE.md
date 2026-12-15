# Provider resilience

GET /tenant-integrations/marketplace distinguishes saved settings from a provider read check. A successful template listing or balance read verifies only that operation. Unknown scope, webhook, sandbox and live delivery fields remain null. A failed check clears the verification timestamp. Rotation invalidates stored verification.

The AI layer protects platform credentials from tenant endpoints. The S3 client bounds connection and read time and limits attempts. Provider-wide circuit breakers, retry classification and reconciliation remain incomplete. Treat timeouts on non-idempotent calls as uncertain outcomes.
