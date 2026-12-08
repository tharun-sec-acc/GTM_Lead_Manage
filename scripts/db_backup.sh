#!/usr/bin/env bash
# ==============================================================================
# GTMProspecting — PostgreSQL Production Automated Backup & Verification Script
# ==============================================================================
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups/postgres}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
DB_CONTAINER="${DB_CONTAINER:-gtm_lead_manage-db-1}"
DB_USER="${POSTGRES_USER:-prospecting}"
DB_NAME="${POSTGRES_DB:-prospecting}"
TIMESTAMP=$(date -u +"%Y%m%d_%H%M%SZ")
BACKUP_FILE="${BACKUP_DIR}/gtmprospecting_${DB_NAME}_${TIMESTAMP}.dump"
CHECKSUM_FILE="${BACKUP_FILE}.sha256"

echo "=== GTMProspecting Backup Started: ${TIMESTAMP} ==="
mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

# 1. Check if DB container is active and healthy
if ! docker ps --format '{{.Names}}' | grep -q "^${DB_CONTAINER}$"; then
    echo "ERROR: Target database container '${DB_CONTAINER}' is not running!" >&2
    exit 1
fi

echo "-> Dumping database '${DB_NAME}' from container '${DB_CONTAINER}'..."
# Dump using PostgreSQL custom format (-F c) which includes compression and supports pg_restore verification
docker exec "${DB_CONTAINER}" pg_dump -U "${DB_USER}" -d "${DB_NAME}" -F c -b -v > "${BACKUP_FILE}"

# 2. Backup Integrity Verification
echo "-> Verifying backup archive integrity..."
if [ ! -s "${BACKUP_FILE}" ]; then
    echo "ERROR: Backup file was created empty! Removing file." >&2
    rm -f "${BACKUP_FILE}"
    exit 1
fi

# Verify using docker pg_restore list table of contents
if ! docker run --rm -i postgres:17 pg_restore --list < "${BACKUP_FILE}" > /dev/null 2>&1; then
    echo "ERROR: Backup verification failed! Archive is corrupted." >&2
    rm -f "${BACKUP_FILE}"
    exit 1
fi
echo "-> Archive integrity verified successfully."

# 3. Generate SHA-256 Checksum
echo "-> Computing SHA-256 checksum..."
sha256sum "${BACKUP_FILE}" > "${CHECKSUM_FILE}"
chmod 600 "${BACKUP_FILE}" "${CHECKSUM_FILE}"

BACKUP_SIZE=$(du -h "${BACKUP_FILE}" | cut -f1)
echo "-> Backup created: ${BACKUP_FILE} (Size: ${BACKUP_SIZE})"

# 4. Enforce Retention Policy
echo "-> Pruning backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -type f \( -name "*.dump" -o -name "*.sha256" \) -mtime "+${RETENTION_DAYS}" -print -delete || true

echo "=== GTMProspecting Backup Completed Successfully ==="
exit 0
