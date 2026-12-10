# Known Defects & Risks

Verified during the 2026-12-10 baseline audit. Severity: C=critical, H=high, M=medium, L=low.

| ID | Severity | Area | Defect / Risk | Status |
|---|---|---|---|---|
| D-01 | H | Security | ~~`auth_allow_anonymous_fallback`~~ RESOLVED 2026-12-10: `anonymous_fallback_active` hard-returns False when `environment=production`, and `validate_environment` emits a startup warning. No change needed. | CLOSED |
| D-09 | H | Security | ~~Market webhook subscriptions were global~~ RESOLVED 2026-12-10: `market_webhook_subscriptions.organization_id` added (migration 0043); list/create/delete scoped to tenant; `validate_safe_url` enforced at creation; tenant-isolation test added. | CLOSED |
| D-02 | H | Integrations | WhatsApp "template approval" must only reflect real Meta status; simulator must not be presented as approval. Studio has `submit-meta`/`refresh-meta` — verify UI labels. | OPEN — verify |
| D-03 | M | Billing | Multi-currency: `renewal_contracts.currency` defaults to INR; verify all money paths use minor units and per-currency price books before claiming international billing. | OPEN |
| D-04 | M | Automation | SSRF exposure on workflow HTTP-request nodes unverified — external URLs must be allowlisted/scheme-restricted. | OPEN |
| D-05 | M | Telephony | No verified PSTN provider credentials; do not claim international calling or E2E encryption. | BLOCKED (credentials) |
| D-06 | M | E-sign | `commerce_proposals_contracts` is an internal audit trail; it is NOT a legally valid e-signature. External provider adapter required. | OPEN |
| D-07 | L | Landing | Fixed field set (name/email/phone/company/message); fully custom form fields not yet supported per page. | PARTIAL (by design, v1) |
| D-08 | L | Docs | Prior reports (IMPLEMENTATION_STATUS.md etc.) claim "Implemented" broadly; treat as unverified until tests/backlog items close. | TRACKING |
