# Local rollout and recovery

## Database isolation pilot

Deploy API and worker context binding together before applying `scripts/customer_events_rls.sql` with psql as the migration owner. Use a separate login without superuser, ownership, role administration, migration role membership or BYPASSRLS for runtime. Verify privileges with `SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user`. Run the opt-in test with TEST_RLS_DATABASE_URL pointing only at a disposable migrated instance with a fixture administrator. The test creates a temporary restricted role and exercises a one-connection pool.

This policy covers only customer_events. A runtime actor able to issue arbitrary SQL can set a custom PostgreSQL variable. Preserve application filters and never permit arbitrary user SQL. Check other existing permissive policies before enablement. If a reader fails, stop that flow and repair its session binding. Do not silently bypass isolation.

## Backup and recovery

Use a scheduled job with DB_CONTAINER, POSTGRES_USER, POSTGRES_DB, BACKUP_DIR, BACKUP_RETENTION_DAYS and BACKUP_REQUIRE_ENCRYPTION=1. Set BACKUP_PASSPHRASE_FILE to an absolute path outside the backup directory containing a high-entropy secret. Restrict its permissions and escrow it separately. Run `bash scripts/db_backup.sh` with Bash, Docker, GnuPG, sha256sum and realpath. The script streams a custom-format dump to GPG, decrypts and checks all archive blocks, then publishes a digest. Nonproduction runs without a key still support legacy plaintext. Copy the archive and digest to protected off-host storage. A digest alone does not authenticate the source.

For a drill, provision a separate empty database with the expected roles and extensions, set POSTGRES_DB to that database and run `bash scripts/db_restore.sh /absolute/path/file.dump.gpg`. Check the displayed target before confirming. Restore uses --clean and a single transaction. Verify Alembic revision, row counts, tenant reads and object references before any cutover. Restore attachments and recordings from the corresponding storage snapshot. Record elapsed time and last recoverable write. The 15 minute RPO and 60 minute RTO remain unproven. Continuous WAL archiving and object version recovery are outstanding.

## Client rollout

Ship the callback page and Google redirect change together. Both login flows now rely on cookies. Use the same-origin Next proxy or a credentialed API origin with matching cookie settings. Legacy API bearer authentication remains supported. Test login, refresh, switch, upload and logout on the deployed domain. A new cross-origin upload in the existing uncommitted composer requires its withCredentials edit.

## Money

The supported currency list is in app/commerce/money.py. Unrecognized codes and input amounts exceeding the supported precision return 422. Quotes round calculated lines and discounts half up, then add tax. Existing float columns are unchanged. Verify provider-specific currency support independently before enabling a checkout currency.
