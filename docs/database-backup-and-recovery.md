# GTMProspecting — Database Backup, Recovery & Diagnostics Manual

**Version**: 1.0.0  
**Database Engine**: PostgreSQL 17.x  
**Storage Engine**: Ext4 / XFS on NVMe, Docker Volume `postgres_data`  
**Last Verified**: 24 November 2026

---

## 1. Automated PostgreSQL Backup Strategy

GTMProspecting utilizes an automated, verified, and checksummed backup strategy implemented via [`scripts/db_backup.sh`](file:///home/tharun/GTM_lead_Manage/scripts/db_backup.sh).

### Key Operational Characteristics
1. **Format**: Uses PostgreSQL Custom Archive format (`-F c`), enabling compression, table-selective restores, and table-of-contents verification without loading data.
2. **Integrity Verification**: Every generated dump is automatically probed with `pg_restore --list`. If the archive header or block catalog is corrupt, the backup aborts with exit code `1` and purges the corrupt file.
3. **Cryptographic Checksumming**: Every dump produces a companion `.sha256` checksum file to protect against bit-rot and tampering.
4. **Configurable Retention**: Default retention is 14 days, configurable via `BACKUP_RETENTION_DAYS`. Older dumps and checksums are pruned automatically.
5. **Security**: Backups are created with `0600` permissions inside a directory restricted to `0700`.

### Execution
```bash
# Ad-hoc execution
./scripts/db_backup.sh

# Environment overrides
BACKUP_DIR=/mnt/secure-backups/postgres BACKUP_RETENTION_DAYS=30 ./scripts/db_backup.sh
```

---

## 2. Backup Encryption (At-Rest & Off-Site)

For HIPAA, SOC2, or enterprise compliance where backups are moved to cloud object storage (AWS S3, Google Cloud Storage, or Azure Blob):

### Encrypting Dumps with AES-256-CBC
```bash
# Encrypt with symmetric key
openssl enc -aes-256-cbc -salt -pbkdf2 \
    -in ./backups/postgres/gtmprospecting_prospecting_20261124_164911Z.dump \
    -out ./backups/postgres/gtmprospecting_prospecting_20261124_164911Z.dump.enc \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE

# Decrypt for restore
openssl enc -d -aes-256-cbc -pbkdf2 \
    -in ./backups/postgres/gtmprospecting_prospecting_20261124_164911Z.dump.enc \
    -out ./backups/postgres/gtmprospecting_prospecting_20261124_164911Z.dump \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE
```

---

## 3. Restore Protocol & Validation

Restoring a database snapshot into the Docker container is automated via [`scripts/db_restore.sh`](file:///home/tharun/GTM_lead_Manage/scripts/db_restore.sh).

### Step-by-Step Execution
1. **Pre-Restore Isolation**: Stop application workers to prevent data mutation during restore:
   ```bash
   docker compose -f docker-compose.prod.yml stop worker scheduler api
   ```
2. **Execute Restore**:
   ```bash
   ./scripts/db_restore.sh ./backups/postgres/gtmprospecting_prospecting_20261124_164911Z.dump --force
   ```
3. **Verification**:
   The script terminates existing non-superuser connections, runs `pg_restore --clean --if-exists`, and validates post-restore counts across tables and leads.
4. **Schema Alignment**:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head
   ```
5. **Restart Services**:
   ```bash
   docker compose -f docker-compose.prod.yml start api worker scheduler
   ```

---

## 4. Connection Pool & Performance Monitoring

GTMProspecting utilizes SQLAlchemy connection pooling with Psycopg 3.

### Connection State Query
```sql
SELECT 
    state,
    count(*) as connections,
    max(now() - state_change) as max_idle_time
FROM pg_stat_activity 
WHERE datname = 'prospecting'
GROUP BY state;
```

### Active Long-Running Queries Diagnostic
```sql
SELECT 
    pid, 
    now() - query_start as duration, 
    query, 
    state 
FROM pg_stat_activity 
WHERE (now() - query_start) > interval '5 seconds' 
  AND state != 'idle';
```

---

## 5. Disk Usage & Table Sizing Diagnostics

To monitor storage usage and plan volume expansions:

```sql
SELECT 
    table_name,
    pg_size_pretty(pg_total_relation_size(quote_ident(table_name))) as total_size,
    pg_size_pretty(pg_relation_size(quote_ident(table_name))) as table_size,
    pg_size_pretty(pg_indexes_size(quote_ident(table_name))) as index_size
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY pg_total_relation_size(quote_ident(table_name)) DESC
LIMIT 15;
```

---

## 6. Migration History & Failure Visibility

The platform tracks migration state in `alembic_version`.

### Verifying Current Head
```bash
# Check running migration version
docker exec -it gtm_lead_manage-api-1 alembic current

# Inspect migration history
docker exec -it gtm_lead_manage-api-1 alembic history --verbose

# Verify schema alignment (must return 0 diffs)
docker exec -it gtm_lead_manage-api-1 alembic check
```
