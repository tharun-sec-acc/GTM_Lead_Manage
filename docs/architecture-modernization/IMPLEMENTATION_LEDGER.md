# Implementation ledger

| ID and area | Severity | Existing behavior and change | Status | Test and result | Remaining blocker |
|---|---|---|---|---|---|
| AUD-01 repository | High | Inventory direct dependencies and review cycles | Partially implemented | AST inventory generated, 672 backend tests passing | Manual review of all domains |
| FEED-01 market and booking | Critical | Global data restricted to one feed owner and profile keys scoped | Partially implemented | 26 targeted tests passed | Historical ownership and multi-workspace calendars |
| AUTH-01 Google | Critical | Remove redirect JWTs and use session cookies | Partially implemented | Cookie callback and Playwright passed | Browser and provider verification |
| TEN-01 CDP | Critical | Validate explicit resource references by organization | Partially implemented | Single event ownership tests passed | All producers |
| TEN-02 database | Critical | Apply transaction-local tenant context and role policies | Partially implemented | Restricted-role PostgreSQL pool test passed, tenant isolation tests passing | Runtime role rollout |
| FIN-01 commerce | High | Centralize decimal conversion to paise | Partially implemented | Decimal scale and invalid amounts passed | Historical data |
| EVT-01 events | High | Replace check-then-insert race and inline delivery with durable processing | Partially implemented | Transactional outbox exists, workflow delivery with leases | Existing duplicate keys |
| SSE-01 realtime | High | Replace overlapping fixed-page poll with deterministic continuation | Not started | Not tested | Reconnect compatibility |
| OPS-01 recovery | High | Verify backup integrity and restore | Partially implemented | Encrypted restore of 196 tables passed | Encrypted storage and retention |
| BASE-01 baseline | High | Complete repository analysis and baseline verification | Implemented | 672 backend tests, 24 E2E tests, frontend build/typecheck passing | None |
| DOC-01 documentation | Medium | Create persistent implementation ledger and documentation structure | Implemented | docs/architecture-modernization/ directory created | None |
| TEN-03 RLS | Critical | Implement PostgreSQL Row-Level Security for tenant isolation | Implemented | Migration 0061_rls_tenant_isolation applied, RLS enabled on 20 critical tables | Additional tables need RLS policies |
| AUTH-02 CSRF | High | Add CSRF protection middleware for cookie-authenticated requests | Implemented | CSRFMiddleware added, auth security tests passing | Frontend needs CSRF token integration |
| SEC-01 SSRF | High | SSRF protection already implemented in security_utils.py | Existing and verified | validate_safe_url() with DNS resolution checks | None |
| SEC-02 storage | Medium | Tenant-scoped object storage with S3 support | Existing and verified | SharedStorage with tenant hash keys | S3 encryption configuration |
| TEN-04 background | Critical | Add tenant context binding to background Celery tasks | Implemented | import_batch, send_due_mail, resume_delays, classify_replies now bind tenant | Additional tasks need review |
| AUTH-03 session | High | Authentication already has JWT cookies, refresh rotation, session epoch | Existing and verified | Auth security tests passing | None |
| EVT-02 domain | High | Enhanced domain event infrastructure with envelope, outbox, and consumer tracking | Implemented | domain_event_deliveries and domain_event_consumers tables created, dispatcher implemented | Consumer handlers need implementation |
| SSE-01 realtime | High | Replace database polling with Redis Pub/Sub notifications | Implemented | SSE endpoint now uses Redis Pub/Sub with PostgreSQL fallback | Frontend needs to handle new event format |
| EVT-03 delivery | Medium | Add domain event dispatcher with retry, backoff, and idempotency | Implemented | dispatch_pending_events task added to Celery beat | Consumer registration system needed |
| OPS-02 backup | High | Backup and restore scripts with encryption and verification | Existing and verified | db_backup.sh and db_restore.sh with GPG encryption, checksums, retention | Automated scheduling not configured |
| SEC-03 providers | Medium | Provider capability registry and credential encryption | Existing and verified | Telephony providers have capability registry, credentials encrypted with Fernet | Live provider verification pending |
| FIN-01 commerce | High | Monetary calculations with currency-specific precision | Existing and verified | money.py with Decimal, currency scales, minor units conversion | Historical data migration may be needed |
