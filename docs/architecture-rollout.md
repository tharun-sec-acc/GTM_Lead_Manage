# InsightPilots architecture rollout

Keep FastAPI and PostgreSQL as the application and transaction boundary. Keep Celery workers independently deployable. Introduce new infrastructure only after measuring the bottleneck it would address.

## Deploying the tenant changes

The market feed has global sources, companies, watchlists, alerts and review state. This release restricts that dataset to a single workspace. It does not partition historical data.

1. Leave `MARKET_FEED_ORGANIZATION_ID` empty in production until the dataset is reviewed. Feed requests return 403, scheduled crawls stop and alerts are withheld. Outside production the default organization owns the feed when the setting is blank.
2. Back up the database. Review historical articles, watchlists, alerts and CRM links for mixed ownership. Quarantine ambiguous rows before enabling the feed. This query identifies suspect CRM links for a proposed owner, but cannot establish ownership of free text.

```sql
SELECT m.id, m.gtm_lead_id, l.organization_id
FROM market_companies AS m
LEFT JOIN leads AS l ON l.id = m.gtm_lead_id
WHERE m.gtm_lead_id IS NOT NULL
  AND (l.organization_id IS NULL OR l.organization_id <> :owner_id);
```

3. Set the same audited organization ID on API and workers and restart them together. Never switch this ID to transfer a dataset. Verify the owner can review companies, a second workspace receives 403, and only the owner's test receiver sees an alert. Subscription CRUD remains tenant scoped. The outbound company field `gtm_lead_id` is now null.
4. To suspend the feed, clear the production setting and restart API and workers. Check in-flight jobs before resuming. For multiple customers, separate public articles from organization-owned matches, reviews, alerts and watchlists before widening access.
5. Booking still uses one organizer controlled by `BOOKING_CALENDAR_ORGANIZATION_ID`. New confirmation keys are hashed with the profile ID. Legacy keys remain readable on that profile. Deploy API replicas together because older code cannot recognize the new keys. No schema migration is required for these changes.

## Remaining work in priority order

| Phase | Implementation and verification |
| --- | --- |
| 1. Production checks | Run the complete backend and browser suites, migrate a restored PostgreSQL snapshot, exercise rollback, and measure restore time. Verify login and Google callback cookie handling, provider capability checks, invoice currency and minor units. Pilot tenant policies with a non-owner database role and transaction-local organization context. Exercise pooled connections across two tenants and missing context. |
| 2. Reliable events | In `app/events/service.py`, ingestion flushes and calls workflow enrollment inline. Failures are logged without durable retry. The idempotency index in `app/events/models.py` permits duplicates. Audit duplicate keys before adding uniqueness by organization. Write versioned outbox records in the same transaction as each business change. Claim with bounded leases, deduplicate by organization, consumer and event ID, and provide audited dead-letter replay. Test rollback, concurrent ingestion and crashes after delivery. |
| 3. Worker isolation | Keep the late acknowledgments and prefetch of one in `app/tasks.py`. Start consumers before routing critical communications, research, media and imports separately. Test queue age under a noisy tenant, enforce provider timeouts and tenant budgets, and verify object access across worker replicas. |
| 4. Performance | Capture query plans and p95 timings for inbox, CRM and customer timelines. Benchmark cursor pagination and tenant-prefixed projections against those baselines. Check projection lag and SSE reconnection under load. |
| 5. Durable automation | Pin each execution to a workflow version. Persist step attempts, leases and external request IDs. Reconcile uncertain provider outcomes before retry. Exercise a complete lifecycle with AI disabled and a tenant budget exhausted. |
| 6. Scale | Measure queue age, latency, error rate and recovery under load and soak tests. Set service objectives from measured demand. Scale workers independently and extract a service only when a measured constraint warrants it. |
