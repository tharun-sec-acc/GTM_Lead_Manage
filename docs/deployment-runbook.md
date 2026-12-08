# GTMProspecting — Production Deployment Runbook

**Document Version**: 2.0.0  
**Target Architecture**: Docker Compose (Multi-Container Monolith), Kubernetes / ECS Compatible  
**Last Verified**: 24 November 2026

---

## 1. System Architecture & Topology

GTMProspecting runs as a decoupled multi-container application with non-root security contexts:

| Service | Container Image | Port / Socket | User / Context | Healthcheck Endpoint / Probe |
| :--- | :--- | :--- | :--- | :--- |
| **`frontend`** | Node 22 Alpine (Next.js 15) | `3000:3000` | `nextjs` (UID 10001) | `wget -qO- http://127.0.0.1:3000/api/health` |
| **`api`** | Python 3.13 Slim (FastAPI) | `8000:8000` | `appuser` (UID 10001) | `curl -f http://localhost:8000/ready` |
| **`worker`** | Python 3.13 Slim (Celery 5.5) | Broker queue | `appuser` (UID 10001) | `celery -A app.tasks:celery_app inspect ping` |
| **`scheduler`** | Python 3.13 Slim (Celery Beat) | Broker schedule | `appuser` (UID 10001) | `/app/attachments/celerybeat-schedule` stat |
| **`db`** | PostgreSQL 17 Alpine | `5432:5432` (internal) | `postgres` | `pg_isready -U prospecting -d prospecting` |
| **`redis`** | Redis 7 Alpine (AOF) | `6379:6379` (internal) | `redis` | `redis-cli ping` |

---

## 2. Initial Deployment Procedure

For fresh servers or staging environments:

### Step 2.1: Host Environment Preparation
Ensure Docker Engine 24+ and Docker Compose v2.20+ are installed:
```bash
docker --version
docker compose version
```

### Step 2.2: Repository Cloning & Configuration
```bash
git clone <repository_url> /opt/gtmprospecting
cd /opt/gtmprospecting

# Create production environment file from template
cp .env.example .env
chmod 600 .env
```

### Step 2.3: Production Environment Validation
Ensure the following variables are configured in `.env`:
```bash
ENVIRONMENT=production
APP_VERSION=1.0.0
GIT_COMMIT_SHA=$(git rev-parse --short HEAD)
BUILD_DATE=$(date -u +%Y-%m-%d)

# Generate a strong 64-character JWT secret
JWT_SECRET_KEY=$(openssl rand -hex 32)
AUTH_ALLOW_ANONYMOUS_FALLBACK=False
COOKIE_SECURE=True
COOKIE_SAMESITE=lax
CORS_ALLOWED_ORIGINS=https://app.yourdomain.com

# PostgreSQL & Redis credentials
POSTGRES_DB=prospecting
POSTGRES_USER=prospecting
POSTGRES_PASSWORD=$(openssl rand -base64 24)
DATABASE_URL=postgresql+psycopg://prospecting:${POSTGRES_PASSWORD}@db:5432/prospecting
REDIS_URL=redis://redis:6379/0

# Encryption Keys (Fernet 32-byte url-safe base64)
GOOGLE_TOKEN_ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
MICROSOFT_TOKEN_ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
ZOHO_TOKEN_ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

# Worker Limits
CELERY_WORKER_CONCURRENCY=4
CELERY_MAX_TASKS_PER_CHILD=1000
```

### Step 2.4: Build and Launch Cluster
```bash
# Build immutable non-root production images
docker compose -f docker-compose.prod.yml build

# Start data stores first
docker compose -f docker-compose.prod.yml up -d db redis

# Wait for database and redis health
docker compose -f docker-compose.prod.yml ps

# Run initial database migration
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head

# Launch all application services
docker compose -f docker-compose.prod.yml up -d
```

### Step 2.5: Initial Verification
```bash
# Verify API readiness (checks DB and Redis connectivity)
curl -s http://localhost:8000/ready | jq .

# Verify Version & Enabled Features
curl -s http://localhost:8000/version | jq .

# Verify Frontend proxy
curl -s http://localhost:3000/api/health | jq .
```

---

## 3. Routine Deployment Procedure (Rolling Updates)

To deploy application updates without service disruption:

### Step 3.1: Fetch Code and Build Images
```bash
git pull origin main
export COMMIT_SHA=$(git rev-parse --short HEAD)
export BUILD_DATE=$(date -u +%Y-%m-%d)

# Build new versioned images
docker compose -f docker-compose.prod.yml build
```

### Step 3.2: Execute Non-Breaking Database Migrations
Always run schema migrations prior to updating API containers:
```bash
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head
```

### Step 3.3: Rolling Container Swap
```bash
# Update API container (takes new traffic)
docker compose -f docker-compose.prod.yml up -d --no-deps api

# Wait for API readiness healthcheck
until curl -s -f http://localhost:8000/ready > /dev/null; do
    echo "Waiting for API readiness..."
    sleep 2
done

# Restart background workers to pick up new tasks
docker compose -f docker-compose.prod.yml up -d --no-deps worker scheduler

# Update frontend interface
docker compose -f docker-compose.prod.yml up -d --no-deps frontend
```

---

## 4. Rollback Runbook

If an updated deployment triggers runtime errors or regression alerts:

### Step 4.1: Fast Application Container Rollback
Revert to the previous git release commit:
```bash
git checkout <previous_commit_sha>
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d --no-deps api worker scheduler frontend
```

### Step 4.2: Database Migration Downgrade (If Required)
If the bad release introduced schema changes:
```bash
# 1. Identify current schema version
docker exec -it gtm_lead_manage-api-1 alembic current

# 2. Revert one revision (or specific target revision)
docker exec -it gtm_lead_manage-api-1 alembic downgrade -1

# 3. Verify clean schema alignment
docker exec -it gtm_lead_manage-api-1 alembic check
```

### Step 4.3: Broker Task Queue Clean-up
If malformed tasks were enqueued by the failed release:
```bash
docker exec -it gtm_lead_manage-redis-1 redis-cli FLUSHDB
docker compose -f docker-compose.prod.yml restart worker scheduler
```

---

## 5. Database Migration Execution

### Pre-Migration Safety Checklist
1. Verify database backup exists (created within the last 60 minutes).
2. Confirm migration is additive (no destructive `DROP COLUMN` or `DROP TABLE` without multi-phase deprecation).
3. Test migration against SQLite test suite and PostgreSQL staging database.

### Running Migrations
```bash
# Check current migration revision
docker exec -it gtm_lead_manage-api-1 alembic current

# Upgrade to latest head
docker exec -it gtm_lead_manage-api-1 alembic upgrade head

# Verify zero discrepancies between SQLAlchemy models and PostgreSQL schema
docker exec -it gtm_lead_manage-api-1 alembic check
```

---

## 6. Backup Procedures

Backups are executed using `scripts/db_backup.sh`:
```bash
# Manual ad-hoc backup
./scripts/db_backup.sh

# Verify generated backup file
ls -la /var/backups/gtmprospecting/
```

### Automated Cron Schedule
Add to `/etc/cron.d/gtmprospecting-backup`:
```cron
# Run daily database backup at 02:00 UTC
0 2 * * * root /opt/gtmprospecting/scripts/db_backup.sh >> /var/log/gtm_backup.log 2>&1
```

---

## 7. Restore Procedures

Restore operations must be tested regularly. To restore into a running PostgreSQL container:

```bash
# 1. Stop background workers to prevent inflight data writes
docker compose -f docker-compose.prod.yml stop worker scheduler api

# 2. Execute restore script with target backup archive
./scripts/db_restore.sh /var/backups/gtmprospecting/prospecting_backup_YYYYMMDD_HHMMSS.sql.gz

# 3. Run alembic upgrade to ensure schema compatibility
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head

# 4. Restart application services
docker compose -f docker-compose.prod.yml start api worker scheduler
```

---

## 8. Service Restart & Maintenance Mode

### Clean Restart of All Services
```bash
docker compose -f docker-compose.prod.yml restart
```

### Service-Specific Restart
```bash
# Restart background workers
docker compose -f docker-compose.prod.yml restart worker scheduler

# Restart API only
docker compose -f docker-compose.prod.yml restart api
```

### Maintenance Mode
To temporarily reject incoming mutations while keeping health checks active:
Set `MAINTENANCE_MODE=True` in `.env` and restart `api`. The API returns HTTP 503 with `"Service under scheduled maintenance"`.

---

## 9. Incident Investigation & Diagnostics

When an operational alert or outage is reported:

### Step 9.1: Health & Readiness Inspection
```bash
curl -i http://localhost:8000/ready
# If 503, look at "checks": {"database": "...", "redis": "..."}
```

### Step 9.2: Container Log Inspection
```bash
# Tail last 200 lines from API
docker logs --tail 200 gtm_lead_manage-api-1

# Tail Celery worker errors
docker logs --tail 200 gtm_lead_manage-worker-1 | grep -i "error\|exception"

# Check PostgreSQL logs
docker logs --tail 100 gtm_lead_manage-db-1
```

### Step 9.3: Queue Depth & Worker Heartbeat
```bash
# Check Celery nodes online
docker exec -it gtm_lead_manage-worker-1 celery -A app.tasks:celery_app status

# Check active / reserved tasks
docker exec -it gtm_lead_manage-worker-1 celery -A app.tasks:celery_app inspect active
docker exec -it gtm_lead_manage-worker-1 celery -A app.tasks:celery_app inspect reserved

# Check Redis queue length
docker exec -it gtm_lead_manage-redis-1 redis-cli LLEN celery
```

### Step 9.4: Database Connection Pool & Locks
```bash
docker exec -it gtm_lead_manage-db-1 psql -U prospecting -d prospecting -c "
SELECT pid, usename, state, query_start, query 
FROM pg_stat_activity 
WHERE state != 'idle' 
ORDER BY query_start ASC;
"
```
