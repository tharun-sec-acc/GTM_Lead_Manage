# GTMProspecting — Production Deployment & Operations Runbook

**Revision**: 1.0.0  
**Target Architecture**: Docker Compose (Multi-Container Monolith), Kubernetes / ECS compatible.

---

## 1. Production Topology & Architecture

The production environment consists of six interconnected containers orchestrated via Docker Compose:

```mermaid
flowchart TD
    subgraph Edge ["External Ingress & Client Traffic"]
        LB["TLS Termination / Reverse Proxy (:443)"]
    end

    subgraph ContainerCluster ["Docker Compose Production Topology (Non-Root)"]
        Frontend["frontend (:3000)<br/>Next.js 15 SSR & API Proxy<br/>User: nextjs (10001)"]
        API["api (:8000)<br/>FastAPI Modular Core<br/>User: appuser (10001)"]
        Worker["worker<br/>Celery Task Worker<br/>User: appuser (10001)"]
        Scheduler["scheduler<br/>Celery Beat Scheduler<br/>User: appuser (10001)"]
        DB[("db (:5432)<br/>PostgreSQL 17 Alpine")]
        Redis[("redis (:6379)<br/>Redis 7 Alpine AOF")]
    end

    LB -->|HTTPS / Static & Web App| Frontend
    LB -->|Direct Webhooks & Carrier Calls| API
    Frontend -->|Same-Origin Internal Proxy| API
    API --> DB
    API --> Redis
    Worker --> DB
    Worker --> Redis
    Scheduler --> Redis
```

### Process Isolation & Users
- **Backend & Workers**: Runs as non-root user `appuser` (UID 10001, GID 10001).
- **Frontend**: Runs as non-root user `nextjs` (UID 10001, GID 10001).
- **Playwright Scraping**: Pre-installed Chromium in `/ms-playwright` with world-readable permissions (`chmod 755`).
- **Security Context**: `security_opt: [no-new-privileges:true]` enforced on all containers.

---

## 2. Environment Configurations

Production deployment requires an explicit `.env` file containing secrets. Never rely on default development fallbacks.

### Critical Production Variables
```bash
# Deployment Environment
ENVIRONMENT=production
APP_VERSION=1.0.0
GIT_COMMIT_SHA=c5e983e
BUILD_DATE=2026-11-24

# Security & Multi-Tenant Authentication
JWT_SECRET_KEY=<generate-random-base64-string-min-64-chars>
AUTH_ALLOW_ANONYMOUS_FALLBACK=False
COOKIE_SECURE=True
COOKIE_SAMESITE=lax
CORS_ALLOWED_ORIGINS=https://app.yourdomain.com

# Database & Broker
POSTGRES_DB=prospecting
POSTGRES_USER=prospecting
POSTGRES_PASSWORD=<strong-random-password>
DATABASE_URL=postgresql+psycopg://prospecting:<strong-random-password>@db:5432/prospecting
REDIS_URL=redis://redis:6379/0

# Celery Concurrency
CELERY_WORKER_CONCURRENCY=4
CELERY_MAX_TASKS_PER_CHILD=1000

# Integrations (Mailbox & Phone)
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REDIRECT_URI=https://app.yourdomain.com/google/oauth/callback
GOOGLE_TOKEN_ENCRYPTION_KEY=<fernet-32-byte-key>

MICROSOFT_TENANT_ID=...
MICROSOFT_CLIENT_ID=...
MICROSOFT_CLIENT_SECRET=...
MICROSOFT_REDIRECT_URI=https://app.yourdomain.com/microsoft/oauth/callback
MICROSOFT_TOKEN_ENCRYPTION_KEY=<fernet-32-byte-key>

PUBLIC_BASE_URL=https://app.yourdomain.com
```

---

## 3. Operational Deployment Commands

### Development vs Production Compose Files
- **Development**:
  ```bash
  docker compose -f docker-compose.yml up -d --build
  ```
- **Production**:
  ```bash
  docker compose -f docker-compose.prod.yml up -d --build
  ```

### Startup Order & Health Verification
Containers start with explicit health dependencies:
1. `db` and `redis` start and verify readiness (`pg_isready` and `redis-cli ping`).
2. `api` starts, runs `alembic upgrade head`, and probes `/ready`.
3. `worker`, `scheduler`, and `frontend` start only after `api` reports healthy.

To check cluster health:
```bash
# Check Docker status
docker compose -f docker-compose.prod.yml ps

# Check API readiness probe
curl -i http://localhost:8000/ready

# Check deployment version and commit SHA
curl -s http://localhost:8000/version | jq .

# Check Celery worker status
docker exec gtm_lead_manage-worker-1 celery -A app.tasks:celery_app inspect ping
```

---

## 4. Zero-Downtime Rolling Update Runbook

When deploying a new application release:

1. **Build and Tag Release Images**:
   ```bash
   export COMMIT_SHA=$(git rev-parse --short HEAD)
   export APP_VERSION="1.1.0"
   export BUILD_DATE=$(date -u +%Y-%m-%d)

   docker compose -f docker-compose.prod.yml build
   ```

2. **Execute Non-Breaking Pre-Migrations**:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head
   ```

3. **Deploy Updated API & Workers**:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --no-deps api
   docker compose -f docker-compose.prod.yml up -d --no-deps worker scheduler
   ```

4. **Verify Readiness**:
   ```bash
   curl -f http://localhost:8000/ready || (echo "Deployment failed" && exit 1)
   ```

5. **Deploy Frontend**:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --no-deps frontend
   ```

---

## 5. Deployment Rollback Protocol

If a release introduces regression errors or runtime alerts:

### Step 1: Immediate Traffic Routing Rollback
Revert container images to the previous stable release tag:
```bash
docker compose -f docker-compose.prod.yml down
# Checkout previous stable git tag
git checkout <previous-stable-tag>

# Start previous stable images
docker compose -f docker-compose.prod.yml up -d
```

### Step 2: Database Migration Downgrade (If Schema Changed)
If the new release introduced a reversible schema migration:
```bash
# Inspect current applied revision
docker exec -it gtm_lead_manage-api-1 alembic current

# Downgrade one revision (e.g. back to 0025)
docker exec -it gtm_lead_manage-api-1 alembic downgrade -1

# Or downgrade to specific revision
docker exec -it gtm_lead_manage-api-1 alembic downgrade 0025_commercials_support_ops
```

### Step 3: Purge Celery Stale Tasks
If invalid tasks were queued by the failed release:
```bash
docker exec -it gtm_lead_manage-redis-1 redis-cli FLUSHDB
docker compose -f docker-compose.prod.yml restart worker scheduler
```

### Step 4: Verification of Rollback
```bash
# Verify health and readiness
curl -f http://localhost:8000/ready
curl -s http://localhost:8000/version | jq .
```

---

## 6. Disaster Recovery & Data Persistence

All stateful data resides in Docker named volumes:
- `postgres_data`: All relational models, leads, deals, users, and audit logs.
- `redis_data`: Redis append-only persistence (AOF).
- `attachments_data`: Proposal PDFs, imported spreadsheets, and Celery beat schedule.

### Automated Volume Backup Script
```bash
#!/bin/bash
BACKUP_DIR="/var/backups/gtmprospecting/$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

# 1. PostgreSQL logical dump
docker exec gtm_lead_manage-db-1 pg_dump -U prospecting prospecting | gzip > "$BACKUP_DIR/postgres.sql.gz"

# 2. Redis AOF dump
docker exec gtm_lead_manage-redis-1 redis-cli BGREWRITEAOF

# 3. Attachments data archive
tar -czvf "$BACKUP_DIR/attachments.tar.gz" -C /var/lib/docker/volumes/gtm_lead_manage_attachments_data/_data .

echo "Backup completed successfully at $BACKUP_DIR"
```
