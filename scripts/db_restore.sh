#!/usr/bin/env bash
# ==============================================================================
# GTMProspecting â€” PostgreSQL Production Restore Script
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

# Compare the supplied file itself, including for older absolute-path sidecars.
read -r expected _ < "$BACKUP_FILE.sha256"
actual=$(sha256sum "$BACKUP_FILE")
[[ "$expected" == "${actual%% *}" ]] || { echo "Backup checksum mismatch" >&2; exit 1; }
archive() {
    if [[ "$BACKUP_FILE" == *.gpg ]]; then
        gpg --batch --pinentry-mode loopback --passphrase-file "${BACKUP_PASSPHRASE_FILE:?missing key file}" --decrypt < "$BACKUP_FILE"
    else
        cat "$BACKUP_FILE"
    fi
}
archive | docker exec -i "$DB_CONTAINER" pg_restore --file=- > /dev/null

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

# Restore atomically. Never disconnect other clients or suppress SQL errors.
archive | docker exec -i -e PGOPTIONS="-c lock_timeout=10s" "$DB_CONTAINER" pg_restore \
    -U "$DB_USER" -d "$DB_NAME" --clean --if-exists --exit-on-error --single-transaction

# 5. Verify restored state
echo "-> Validating restored table counts..."
LEAD_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -t -c "SELECT COUNT(*) FROM leads;" | tr -d '[:space:]')
TABLE_COUNT=$(docker exec "${DB_CONTAINER}" psql -U "${DB_USER}" -d "${DB_NAME}" -t -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public';" | tr -d '[:space:]')

echo "-> Restored database contains ${TABLE_COUNT} public tables and ${LEAD_COUNT} lead records."
echo "=== GTMProspecting Restore Completed Successfully ==="
exit 0
