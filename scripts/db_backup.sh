#!/usr/bin/env bash
# ==============================================================================
# GTMProspecting â€” PostgreSQL Production Automated Backup & Verification Script
# ==============================================================================
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups/postgres}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
DB_CONTAINER="${DB_CONTAINER:-gtm_lead_manage-db-1}"
DB_USER="${POSTGRES_USER:-prospecting}"
DB_NAME="${POSTGRES_DB:-prospecting}"
TIMESTAMP=$(date -u +"%Y%m%d_%H%M%SZ")
umask 077
[[ "$DB_NAME" =~ ^[A-Za-z0-9_]+$ && "$RETENTION_DAYS" =~ ^[0-9]+$ ]] || exit 2
mkdir -p "$BACKUP_DIR"

prefix="gtmprospecting_${DB_NAME}_"
file="${prefix}${TIMESTAMP}.dump"
key="${BACKUP_PASSPHRASE_FILE:-}"
if [[ -n "$key" ]]; then
    [[ -s "$key" ]] || { echo "Missing backup passphrase file" >&2; exit 1; }
    file+=".gpg"
elif [[ "${ENVIRONMENT:-}" == production || "${BACKUP_REQUIRE_ENCRYPTION:-}" == 1 ]]; then
    echo "BACKUP_PASSPHRASE_FILE is required" >&2
    exit 1
fi
if [[ -n "$key" ]]; then key=$(realpath "$key"); fi
cd "$BACKUP_DIR"
tmp=$(mktemp .backup.XXXXXXXX)
trap 'rm -f -- "$tmp" "$tmp.sha256"' EXIT
dump() { docker exec "$DB_CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc -b; }
archive() {
    if [[ -n "$key" ]]; then
        gpg --batch --pinentry-mode loopback --passphrase-file "$key" --decrypt < "$tmp"
    else
        cat "$tmp"
    fi
}
if [[ -n "$key" ]]; then
    dump | gpg --batch --pinentry-mode loopback --passphrase-file "$key" --symmetric --cipher-algo AES256 > "$tmp"
else
    dump > "$tmp"
fi
# Read the entire archive, including data blocks, before publishing.
archive | docker exec -i "$DB_CONTAINER" pg_restore --file=- > /dev/null
digest=$(sha256sum "$tmp")
echo "${digest%% *}  $file" > "$tmp.sha256"
[[ ! -e "$file" ]] || exit 1
mv "$tmp" "$file"
mv "$tmp.sha256" "$file.sha256"
echo "Verified backup $file"
find . -maxdepth 1 -type f \
    \( -name "${prefix}*.dump" -o -name "${prefix}*.dump.gpg" -o -name "${prefix}*.dump.sha256" -o -name "${prefix}*.dump.gpg.sha256" \) \
    -mtime "+$RETENTION_DAYS" -delete
