# InsightPilots system architecture

```mermaid
flowchart LR
    UI[Next.js] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    UI -->|SSE via fetch| API
    Beat[Celery Beat] --> Broker[(Redis)]
    Broker --> Worker[Celery workers]
    Worker --> DB
    Worker -->|event delivery tasks| Broker
    API --> Files[Document storage adapter]
    Files --> Local[Docker volume]
    Files -. configured bucket .-> S3[Private S3 storage]
    API --> OTel[OpenTelemetry]
    Worker --> OTel
```

The API and workers share SQLAlchemy models and application services. The deployment can split Celery queues. The diagram shows the application data path. Asterisk and browser media use a separate runtime. The [verification report](../architecture-modernization/VERIFICATION_REPORT.md) distinguishes local checks from production evidence.
