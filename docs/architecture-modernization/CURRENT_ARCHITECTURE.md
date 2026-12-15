# Current architecture

Next.js pages call FastAPI routers registered in `backend/app/main.py`. Auth dependencies resolve membership and a SQLAlchemy session. Services and some routes commit directly. PostgreSQL stores business state. Celery Beat dispatches scheduled work through Redis. The worker configuration uses late acknowledgments and prefetch one. Asterisk runs in a separate Compose configuration.

Customer event ingestion flushes before synchronous workflow enrollment. Enrollment exceptions can be logged without a durable retry. Connectors also construct events directly. SSE polls the event table. See the import map for module-level dependencies and cycles. OpenTelemetry instrumentation is present, with collector and observability Compose configuration. Coverage under failure has not been certified.
