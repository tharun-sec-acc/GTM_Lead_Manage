# Deployment settings

| Variable | Use |
|---|---|
| MARKET_FEED_ORGANIZATION_ID | Single audited owner of legacy feed |
| BOOKING_CALENDAR_ORGANIZATION_ID | Single production calendar workspace |
| CELERY_WORKER_QUEUES | Comma-separated queue list for one worker pool |
| CELERY_WORKER_CONCURRENCY | Production worker concurrency |
| ATTACHMENT_S3_BUCKET | Private bucket for new documents. Blank keeps local storage |
| ATTACHMENT_S3_ENDPOINT | Optional trusted S3-compatible endpoint |
| BACKUP_PASSPHRASE_FILE | Absolute path to protected GnuPG secret file |
| BACKUP_REQUIRE_ENCRYPTION | Set to 1 to fail closed independently of ENVIRONMENT |
| TEST_RLS_DATABASE_URL | Disposable PostgreSQL fixture with role creation privileges only |

See the root environment examples for remaining settings. Supply real secrets using a protected deployment mechanism. Never copy fixture administrator credentials into runtime configuration.
