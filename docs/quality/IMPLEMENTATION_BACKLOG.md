# Implementation Backlog — dependency-aware

Ordered per directive Phase 12. Status synced with `FEATURE_REGISTRY.json`.

## Priority 0 — Existing correctness (audit first)

- [x] Webhook signature validation verified 2026-12-10: Razorpay HMAC-SHA256 (`commerce/razorpay.py`), Meta `x-hub-signature-256` (`conversations/routes.py:543`), market-intel dispatch signs with per-sub secret + `validate_safe_url` SSRF guard (scheme/host/IP-literal/DNS checks in `security_utils.py`).
- [x] Tenant isolation defect found & fixed: market webhook subscriptions were global → now org-scoped (migration 0043 + isolation test). Broader two-org sweep still open.
- [x] `auth_allow_anonymous_fallback` verified safe: hard-disabled when `environment=production` (`config.py:193`) + startup warning.
- [ ] Check `settings.auth_allow_anonymous_fallback` cannot be enabled in production config. (covered above — keep as regression watch)
- [ ] Audit money handling: confirm minor-unit integers everywhere (commerce uses `*_cents` — verify no float paths).

## Priority 1 — Shared foundations

- [x] **M22 AI provider abstraction (foundation)** — DONE 2026-12-10: `app/ai/service.py` unified `converse_json` with Bedrock + OpenAI-compatible adapters, tenant credential resolution, env defaults (`AI_PROVIDER`, `OPENAI_COMPATIBLE_*`); 6/6 tests. All `app.bedrock` callers migrated (cdbf771); Anthropic native adapter + Bedrock fallback chain added (9e3db2c); 8/8 tests. Remaining: RAG/knowledge infra, token/cost tracking, prompt versioning.
- [~] **M05 automation hardening** — http_request action node added with validate_safe_url SSRF guard, method allowlist, timeout cap, no redirects (7dd33a1; 2 tests). Remaining: node-level retry/backoff, execution budgets, wait-until/scheduled nodes.
- [ ] Domain event outbox — `app/events` ingests customer events; verify transactional outbox for domain events (deal.closed_won → project creation idempotency).

## Priority 2 — Acquisition & conversion

- [x] **M12 Landing Pages** — DONE 2026-12-10 (backend `app/landing`, migration 0042, frontend `/landing` + `/p/[slug]`, 5/5 tests).
- [ ] M12 follow-ups: custom form fields per page, A/B variants, embed widget script, custom domains.
- [x] M02 registry adapters: GLEIF open registry DONE 2026-12-10 (`POST /api/prospecting/gleif/search`, 2 tests pass). SEC EDGAR (`/edgar/search`) DONE 2026-12-10 (2 tests). Next: UK Companies House (free API key), ABN (data.gov.au bulk), OSM/Nominatim.
- [ ] M07 email designer: block-based template builder on top of `email_templates` + versioning.
- [ ] M11 content studio: brand kits + content calendar first; video render pipeline is a larger follow-up.
- [ ] M13 acquisition workspace: market-plan entity linking prospecting + campaigns + attribution.

## Priority 3 — Communication

- [ ] M06 WhatsApp: persistent session state machine, broadcast campaigns, human handoff.
- [ ] M08 telephony: verify provider adapters; IVR/queue config.
- [ ] M09 omnichannel: assignment/SLA/escalation, additional channels.
- [ ] M14 meetings: concurrency-safe booking (DB constraint/locking), round-robin.

## Priority 4 — Commercial operations

- [ ] M15 contracts: external e-sign provider adapter (e.g., authorized provider) — current ProposalContract is internal audit trail only; do not claim legal e-sign.
- [ ] M17 finance: recurring invoices, credit/debit notes, refunds, multi-currency price books, webhook idempotency tests.
- [ ] M16 OCR: classification + review workflow + confidence gating before financial sync.
- [ ] M18 projects: timesheets, Gantt data model, closed-won → project idempotent automation.
- [ ] M19 helpdesk: SLA breach scheduler, KB public site, merge/split.

## Priority 5 — Advanced platform

- [ ] M21 analytics: scheduled exports (CSV verified; PDF/Excel), metric lineage docs.
- [ ] M23 agency: subaccount provisioning + authorized cross-tenant access model.
- [~] M24 developer platform: scoped tenant API keys DONE (`app/developer`, ipk_* hashed keys, scopes, rotation, `/verify`; migration 0044; 5 tests). Remaining: usage metering/rate limits, developer docs, catalog UI.

## Verification status snapshot

- `backend/tests/test_landing_pages.py`: 5/5 PASSED (2026-12-10, SQLite fixtures).
- Frontend `tsc --noEmit`: clean after landing pages addition.
- Full backend suite: not run this session (see `backend/quality_test_results.json` for last full run).
