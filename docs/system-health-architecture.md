# GTMProspecting — Observability, Telemetry & System Health Architecture

**Version**: 1.0.0  
**Status**: Implemented & Verified in Production Runtime  
**Audience**: Site Reliability Engineering (SRE), Platform Engineering & DevOps

---

## 1. System Health Architecture Overview

GTMProspecting implements a multi-tier observability framework combining process liveness probes, deep dependency readiness checks, structured correlation ID logging, asynchronous queue depth monitoring, and an administrative health console.

```mermaid
flowchart TD
    Client["Client Browser / Webhook Provider"] -->|HTTP Request| EdgeProxy["Next.js Proxy / Nginx Ingress"]
    EdgeProxy -->|Passes / Injects X-Request-ID| FastAPICore["FastAPI Application Core"]

    subgraph ObservabilityFramework ["FastAPI Observability Middleware & Probes"]
        CorrMiddleware["CorrelationIdMiddleware<br/>Injects & Traces X-Request-ID"]
        LivenessProbe["GET /health<br/>Process & Event Loop Health"]
        ReadinessProbe["GET /ready<br/>Active DB & Redis Probing"]
        AdminTelemetry["GET /api/admin/health<br/>Telemetry & Queue Depth Console"]
        SearchProbe["GET /api/search<br/>Tenant Scoped Global Discovery"]
    end

    FastAPICore --> CorrMiddleware
    FastAPICore --> LivenessProbe
    FastAPICore --> ReadinessProbe
    FastAPICore --> AdminTelemetry

    AdminTelemetry -->|SELECT 1 & Pool Stats| Postgres[(PostgreSQL 17)]
    AdminTelemetry -->|LLEN celery & Info| Redis[(Redis 7)]
    AdminTelemetry -->|inspect.ping| CeleryCluster["Celery 5.5 Workers"]
    AdminTelemetry -->|Schedule file stat| CeleryBeat["Celery Beat Scheduler"]
```

---

## 2. Telemetry Endpoints & Health Probes

### 2.1. Liveness Probe (`GET /health`)
- **Purpose**: Verifies that the FastAPI process is alive and responsive to incoming HTTP requests.
- **Payload**:
  ```json
  {
    "status": "ok",
    "healthy": true,
    "service": "gtmprospecting-api",
    "environment": "production",
    "timestamp": "2026-11-24T16:46:36.988195+00:00"
  }
  ```
- **HTTP Code**: 200 OK.

### 2.2. Readiness Probe (`GET /ready`)
- **Purpose**: Validates database and cache connectivity prior to directing production traffic to the container.
- **Probe Logic**:
  1. Executes `SELECT 1` against PostgreSQL using Psycopg 3.
  2. Executes `redis.ping()` with a 2-second socket timeout.
- **HTTP Code**: HTTP 200 when ready, HTTP 503 when degraded.
- **Payload**:
  ```json
  {
    "status": "ready",
    "service": "gtmprospecting-api",
    "checks": {
      "database": "connected",
      "redis": "connected"
    },
    "version": "1.0.0",
    "commit_sha": "c5e983e",
    "timestamp": "2026-11-24T16:46:41.402566+00:00"
  }
  ```

### 2.3. System Health Administration Console (`GET /api/admin/health`)
- **Access Control**: Requires authenticated tenant admin (`role >= "admin"`).
- **Diagnostics Gathered**:
  - **Database**: Connection pool size, checkedin, checkedout, and overflow statistics.
  - **Redis Broker**: Socket ping latency (ms), queue depth (`LLEN celery`), memory consumption.
  - **Celery Workers**: Online worker node count and node names via `inspect.ping()`.
  - **Scheduler**: Timestamp of last beat schedule write and heartbeat age.
  - **Tenant Metrics**: Total active leads, contacts, and import batches.
  - **Integrations**: Connected state for Google Workspace, Microsoft 365, and Zoho CRM.
  - **Job Queues**: Recent background jobs with failure reasons and retry controls.

---

## 3. Structured Logging & Correlation IDs

Every HTTP request passing through the FastAPI gateway is intercepted by `CorrelationIdMiddleware`:
1. Extracts `X-Request-ID` from request headers or generates a random UUID4.
2. Injects `X-Request-ID` into request state and appends it to response headers.
3. Outputs structured log lines containing:
   ```text
   request_id=f47ac10b-58cc-4372-a567-0e02b2c3d479 method=GET path="/api/crm/deals" status=200 latency_ms=4.12
   ```
4. Sensitive customer data, OAuth tokens, and passwords are never logged.

---

## 4. Frontend Administration Dashboard

Located at [`Administration → System Health`](file:///home/tharun/GTM_lead_Manage/frontend/app/settings/health/page.tsx):
- Displays live status indicator badges for Cluster, Database, Redis, and Celery.
- Auto-refreshes every 15 seconds with manual refresh override.
- Allows inspecting background task errors with a one-click **"Retry Job"** action that idempotently re-queues failed jobs.
