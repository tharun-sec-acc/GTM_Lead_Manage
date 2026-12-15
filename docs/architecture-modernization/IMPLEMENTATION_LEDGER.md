# Implementation ledger

| ID and area | Severity | Existing behavior and change | Status | Test and result | Remaining blocker |
|---|---|---|---|---|---|
| AUD-01 repository | High | Inventory direct dependencies and review cycles | Partially implemented | AST inventory generated | Manual review of all domains |
| FEED-01 market and booking | Critical | Global data restricted to one feed owner and profile keys scoped | Partially implemented | 26 targeted tests passed across preceding runs | Historical ownership and multi-workspace calendars |
| AUTH-01 Google | Critical | Remove redirect JWTs and use session cookies | Partially implemented | Cookie callback and Playwright passed | Browser and provider verification |
| TEN-01 CDP | Critical | Validate explicit resource references by organization | Partially implemented | Single event ownership tests passed | All producers |
| TEN-02 database | Critical | Apply transaction-local tenant context and role policies | Partially implemented | Restricted-role PostgreSQL pool test passed | Runtime role rollout |
| FIN-01 commerce | High | Centralize decimal conversion to paise | Partially implemented | Decimal scale and invalid amounts passed | Historical data |
| EVT-01 events | High | Replace check-then-insert race and inline delivery with durable processing | Not started | Concurrent writes and rollback | Existing duplicate keys |
| SSE-01 realtime | High | Replace overlapping fixed-page poll with deterministic continuation | Not started | Burst and tenant tests | Reconnect compatibility |
| OPS-01 recovery | High | Verify backup integrity and restore | Partially implemented | Encrypted restore of 196 tables passed | Encrypted storage and retention |
