#!/usr/bin/env bash
# ==============================================================================
# GTMProspecting — PostgreSQL Production Restore Script
# ==============================================================================
set -euo pipefail

if [ "$#" -lt 1 ]; then
    echo "Usage: $0 <path_to_backup.dump> [--force]" >&2
    exit 1
fi

BACKUP_FILE="$1"
FORCE="${2:-}"
DB_CONTAINER="${DB_CONTAINER:-gtm_lead_manage-db-1}"
DB_USER="${POSTGRES_USER:-prospecting}"
DB_NAME="${POSTGRES_DB:-prospecting}"

if [ ! -f "${BACKUP_FILE}" ]; then
    echo "ERROR: Backup file '${BACKUP_FILE}' not found!" >&2
    exit 1
fi

# 1. Verify Checksum if present
CHECKSUM_FILE="${BACKUP_FILE}.sha256"
if [ -f "${CHECKSUM_FILE}" ]; then
    echo "-> Verifying SHA-256 checksum..."
    (cd "$(dirname "${BACKUP_FILE}")" && sha256sum -c "$(basename "${CHECKSUM_FILE}")")
fi

# 2. Confirmation prompt unless --force
if [ "${FORCE}" != "--force" ] && [ "${FORCE}" != "-y" ]; then
    echo "WARNING: This will overwrite data in database '${DB_NAME}' inside container '${DB_CONTAINER}'!"
    read -r -p "Are you sure you want to proceed? [y/N] " response
    case "$response" in
        [yY][eE][sS]|[yY]) ;;
        *) echo "Restore aborted by user."; exit 0 ;;
    esac
fi

echo "=== GTMProspecting Restore Started ==="

# 3. Terminate active client connections to avoid restore locks
echo "-> Terminating non-superuser database connections..."
docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -c "
SELECT pg_terminate_backend(pid) 
FROM pg_stat_activity 
WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();
" > /dev/null 2>&1 || true

# 4. Perform Restore using pg_restore
echo "-> Restoring schema and data from '${BACKUP_FILE}'..."
docker exec -i "${DB_CONTAINER}" pg_restore -U "${DB_USER}" -d "${DB_NAME}" --clean --if-exists -v < "${BACKUP_FILE}" || {
    EXIT_CODE=$?
    # pg_restore returns 1 on warnings (e.g. drop table when table doesn't exist yet)
    if [ $EXIT_CODE -gt 1 ]; then
        echo "ERROR: pg_restore exited with error code $EXIT_CODE" >&2
        exit $EXIT_CODE
    fi
}

# 5. Verify restored state
echo "-> Validating restored table counts..."
LEAD_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -t -c "SELECT COUNT(*) FROM leads;" | tr -d '[:space:]')
TABLE_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -t -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public';" | tr -d '[:space:]')

echo "-> Restored database contains ${TABLE_COUNT} public tables and ${LEAD_COUNT} lead records."
echo "=== GTMProspecting Restore Completed Successfully ==="
exit 0
