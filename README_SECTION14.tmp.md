## 14. Final Communication Platform Pass (2026-12-15)

This pass closes the remaining communication-platform gaps and records the checks run on 2026-12-15. It does not claim live carrier, Meta, Google, LinkedIn or Twilio verification.

### Completed and verified through automated tests

| Capability | Implementation | Verification in this pass |
| :--- | :--- | :--- |
| Provider-authenticated recording retrieval | `app/telephony/recording_retrieval.py`, hooks in `recording_pipeline.py`, routes in `app/telephony/routes.py`, migration `0057_provider_recordings` | `tests/test_recording_retrieval.py` (5 passed): HTTPS + host allowlist, DNS public-IP check, redirect block, ownership check on Twilio account paths, tenant credentials required, size/time caps, magic-byte media check, SHA-256 checksum, tenant-directory storage, idempotent re-retrieval, playback/download/delete/purge, tenant isolation |
| Messenger + Instagram inbound webhooks | `process_meta_messaging_webhook` in `app/conversations/routes.py`; `app/advertising/routes.py` dispatches only messaging payloads (`entry.messaging`/`standby` or messaging-change fields) for object `page`/`instagram`; Lead Ads `leadgen` payloads stay in the lead-capture flow | `tests/test_meta_inbound_webhooks.py` (5 passed) and `tests/test_advertising_lead_capture.py` (all passed, including the signed idempotent Meta lead webhook): verify token challenge, HMAC signature, tenant resolved only from connected `ConversationAccount` matching recipient id, message/postback ingestion, attachment placeholder, echo ignore, delivery/read status updates, idempotency, unknown object ignored |
| Server-side inbox filters and management | `conversations/service.py` (views, counts, pagination, bulk update), routes `/inbox/list`, `/inbox/filter-counts`, `/inbox/bulk`, `/inbox/{id}/snooze`, `/inbox/{id}/unread`; migration `0058_conversation_snooze`; `/omnichannel` view chips, counts, quick actions and bulk-select wired to these APIs | `tests/test_inbox_filters.py` (3 passed): view filters, counts, pagination, snooze, unread, bulk assignment/read/resolve, org isolation |
| Meta Embedded Signup | `POST /meta/embedded-signup`, `GET /meta/embedded-signup/config`; `MetaOAuthClient.exchange_code(..., redirect_uri="")`; `MetaService.complete_embedded_signup`; `components/meta-embedded-signup.tsx` mounted on Meta card in `/settings/integrations` | `tests/test_meta_embedded_signup.py` (4 passed): config endpoint without secret, 401 unauthenticated, 403 read-only, mock Graph code exchange with no redirect URI, page + Instagram + WhatsApp account registration for the authenticated org only, WABA phone discovery, failed exchange leaves no connection |
| Composer depth | `components/unified-composer.tsx`, `app/omnichannel/page.tsx`, `app/conversations/{schemas,routes,service}.py`, `app/email_sender.py`: reply/reply-all/forward with consent checks, rich markdown-safe HTML, `In-Reply-To`/`References` email threading and `Fwd:` subject, WhatsApp interactive buttons/media and template conflict validation, per-conversation/channel draft persistence, upload progress/retry, capability accounts list, and real delivery-state rendering | `tests/test_composer_capabilities.py` (3 passed) plus frontend typecheck/build |
| Twilio OAuth and REST adapter | Existing backend OAuth flow, encrypted token storage, state/refresh handling and Bearer REST adapter (`app/twilio/*`, `app/telephony/providers/twilio.py`); new Twilio connection card on `/settings/integrations` (connect, callback handling, verify, disconnect) | New `tests/test_twilio_linkedin_oauth.py` (3 passed total across Twilio + LinkedIn): OAuth callback/encrypted token, Bearer REST adapter, connection + verify + refresh routes |
| LinkedIn organization posting | Existing LinkedIn org page listing and organization post endpoints plus token refresh persistence | New `tests/test_twilio_linkedin_oauth.py` (3 passed total): org page listing, org post payload/endpoint, refresh token persistence |
| SIPp load-test harness | `sipp/uas_call.xml`, `sipp/uac_call.xml`, `sipp/uac_call_media.xml`, `sipp/uac_call_failure.xml`, `sipp/register_uac.xml`, `scripts/run_sipp_load.sh`, `scripts/run_sipp_container.sh`, `scripts/summarize_sipp.py`, `scripts/gen_sipp_audio_pcap.py` | Executed against a dedicated controlled Asterisk 20 container (`ip-sipp-asterisk`) on Docker network `ip-sipp-net`; no live app or PSTN calls were used |
| Observability isolation fix | `tests/test_observability.py` business-span test now binds the module tracer to a local `TracerProvider` instead of replacing the process-global provider | Test passes with `OTEL_ENABLED=true` set in the container environment |

### SIPp results against the controlled Asterisk 20 stack

Target: `ip-sipp-asterisk:5060`, destination `1001` (Answer + Echo), duration about 3 s, calls per level = concurrency × 5. Each level ran with `scripts/run_sipp_load.sh` inside the `ip-sipp:local` container. Raw results are in `sipp/results/signalling/` and `sipp/results/media/`.

Signalling only (`MEDIA=0`):

| Concurrency | Calls | Success | Failed | Retransmissions | Setup latency avg | Average call duration |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 5 | 25 | 25 (100%) | 0 | 0 | 4 ms | 3011 ms |
| 10 | 50 | 50 (100%) | 0 | 0 | 3 ms | 3009 ms |
| 25 | 125 | 125 (100%) | 0 | 0 | 3 ms | 3010 ms |
| 50 | 250 | 250 (100%) | 0 | 0 | 3 ms | 3009 ms |
| 100 | 500 | 500 (100%) | 0 | 0 | 3 ms | 3009 ms |

Media (`MEDIA=1`, 100 RTP packets per call):

| Concurrency | Calls | Success | Failed | Retransmissions | Setup latency avg | Average call duration |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 5 | 25 | 25 (100%) | 0 | 0 | 8 ms | 3016 ms |
| 10 | 50 | 50 (100%) | 0 | 0 | 2 ms | 3010 ms |
| 25 | 125 | 125 (100%) | 0 | 0 | 2 ms | 3010 ms |
| 50 | 250 | 250 (100%) | 0 | 0 | 2 ms | 3010 ms |
| 100 | 500 | 500 (100%) | 0 | 0 | 2 ms | 3010 ms |

- Media evidence: the concurrency=100 SIPp log reports `50000 Total RTP pckts sent` (500 calls × 100 packets). A single-call Asterisk RTP debug capture shows real echo traffic: `75 Sent RTP packet to` and `75 Got  RTP packet from` lines. The single-call CSV is in `sipp/results/media_rtp_evidence.csv`.
- Busy-path check: a call to destination `600` (Busy) returned SIP `486`; success 1/1.
- Resource samples: `sipp/results/resources_signalling.csv` has 5 samples during the concurrency=100 run (Asterisk CPU avg 12.18%, peak 18.83%; SIPp CPU avg 2.06%, peak 3.60%; peak 41 active channels; Asterisk memory about 125–139 MiB). `sipp/results/resources_media.csv` has 32 samples across the media run (Asterisk CPU avg 7.70%, peak 24.36%; SIPp CPU avg 4.22%, peak 10.93%; peak 40 active channels; Asterisk memory about 126–131 MiB).
- Caveat: these are loopback/lab results on one shared Docker host with a test Asterisk container, not a production capacity guarantee. Live PSTN, carrier SIP trunks and real two-party audio still need verification.

### Migration checks

Migrations were tested against PostgreSQL test databases (not the development database):

| Check | Result |
| :--- | :--- |
| Fresh database: `alembic upgrade head` from `0001` | Exit 0, head `0058_conversation_snooze` |
| Fresh database: `alembic check` | `No new upgrade operations detected.` (exit 0) after aligning ORM nullability/types with existing migrations and importing `app.customer`, `app.linkedin`, `app.twilio`, `app.meta` models in `migrations/env.py` |
| Upgrade database: `0053_call_fact_status` → `0058_conversation_snooze` | Exit 0; verified columns/tables `conversation_accounts`, `oauth_connections`, `snoozed_until` |

The migration test `test_company_intelligence.py::test_additive_migration_preserves_existing_leads` also passes after the model alignment.

### Backend regression and focused checks

- Initial full backend regression run (before fixes): `3 failed, 635 passed, 4 warnings` in 2951.20 s (49:11). Failures were: Meta webhook dispatch hijacking `object=page` Lead Ads payloads; Alembic model/migration drift; and the observability test failing when `OTEL_ENABLED=true` because it tried to replace the global tracer provider.
- Fixes: payload-based Meta webhook dispatch; ORM nullable/type alignment with migrations and missing model imports in `migrations/env.py`; local tracer binding in `tests/test_observability.py`; new Twilio/LinkedIn OAuth test fixture updated to store a refresh token.
- Focused post-fix run: `64 passed` across `test_advertising_lead_capture.py`, `test_meta_inbound_webhooks.py`, `test_observability.py`, `test_company_intelligence.py::test_additive_migration_preserves_existing_leads`, `test_twilio_linkedin_oauth.py` and `test_composer_capabilities.py` (then `test_twilio_linkedin_oauth.py` alone: 3 passed after fixture fix).
- Final full backend regression run after fixes: {{FULL_RESULT}}
- `python -m compileall -q app`: passed (exit 0).
- `alembic heads`: `0058_conversation_snooze (head)`.
- Frontend `npm run typecheck`: passed (exit 0).
- Frontend `npm run build`: passed (exit 0), compiled all 50 routes, including `/settings/integrations` with the Twilio connection card.

### Earlier items in this pass set (reported previously, not re-run on 2026-12-15)

- Portals backend + partner/vendor tabs, configurable AI agents with actions, industry editions: focused tests 14 passed; frontend typecheck clean.

### Provider readiness matrix

| Provider | Outbound send | Inbound webhook | Recording retrieval | Live verification |
| :--- | :---: | :---: | :---: | :--- |
| Asterisk 20 (self-hosted) | Implemented | Implemented (ARI/AMI) | Local pipeline + checksum | SIPp-style lab signalling/media tested against controlled Asterisk 20; live app stack/PSTN not verified |
| Twilio | Implemented | Implemented | Implemented (authenticated `.json` → `.wav`) | OAuth/REST mocked tests pass; blocked on live credentials |
| Vonage | Implemented | Implemented | Implemented (authenticated API) | Blocked on credentials |
| Telnyx | Implemented | Implemented | Implemented where recording URL is returned | Blocked on credentials |
| WhatsApp Cloud API | Implemented | Implemented | Not applicable | Blocked on Meta credentials/review |
| Messenger / Instagram | Implemented | Implemented this pass | Not applicable | Blocked on Meta app/webhook setup |
| SMS/Email via existing providers | Implemented | Implemented | Not applicable | Needs live credentials for send checks |
| LinkedIn organization posting | Implemented | Not applicable | Not applicable | Mocked tests pass; blocked on LinkedIn app credentials/scopes |

### Meta integration status

- Backend OAuth, Embedded Signup code exchange and WhatsApp asset registration are covered by mocked Graph tests.
- Frontend SDK component loads the Facebook JS SDK with non-secret app id/config id from an authenticated backend endpoint. The app secret stays on the server.
- Live Embedded Signup needs `META_APP_ID`, `META_APP_SECRET`, `META_OAUTH_CONFIG_ID` and Meta app configuration (WhatsApp product, redirect/allowed domains, webhook callback subscription for `page`/`instagram`, app review where required).

### Remaining external blockers and not-verified items

- Live carrier and PSTN verification: Twilio/Vonage/Telnyx/trunk credentials and authorization for paid test calls. D-05 stays open.
- Meta live verification: Meta app credentials, Embedded Signup configuration and webhook subscription approval.
- Twilio and LinkedIn live OAuth/REST verification: real app credentials and callback/scope approval. Backend paths are covered with mocked HTTP and database tests; UI was compiled but not visually inspected in a browser in this pass.
- Google live OAuth verification: real Google OAuth credentials and a consent flow. Setup steps remain: create a Google Cloud OAuth web client, add `{PUBLIC_BASE_URL}/auth/google/callback` as an authorized redirect URI (and the frontend origin where used), set `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` plus `GOOGLE_LOGIN_REDIRECT_URI`/`FRONTEND_BASE_URL`, then test sign-in, new registration, invalid state, expired state and logout.
- Observability stack live-data query verification and 90-day metrics tier remain as previously documented.
- Playwright/two-browser audio, live SSE and real app-stack load tests were not run in this pass.

### Setup and verification commands

```bash
# Backend focused tests (from backend/)
PYTHONPATH=. python -m pytest tests/test_inbox_filters.py tests/test_meta_inbound_webhooks.py tests/test_recording_retrieval.py tests/test_meta_embedded_signup.py tests/test_composer_capabilities.py tests/test_twilio_linkedin_oauth.py -q
python -m alembic upgrade head
python -m alembic check
# Frontend
cd frontend && npm run typecheck && npm run build
# SIPp against controlled internal Asterisk on Docker network ip-sipp-net
# (example from container using scripts/run_sipp_load.sh)
TARGET_HOST=ip-sipp-asterisk TARGET_PORT=5060 DESTINATION=1001 MEDIA=0 scripts/run_sipp_load.sh
TARGET_HOST=ip-sipp-asterisk TARGET_PORT=5060 DESTINATION=1001 MEDIA=1 scripts/run_sipp_load.sh
```
