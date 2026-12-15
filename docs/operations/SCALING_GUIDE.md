# Scaling worker pools

A plain worker consumes all named queues. To run a dedicated pool use a command such as `celery -A app.tasks:celery_app worker -Q media --concurrency=1 --hostname=media@%h`. Keep at least one consumer on celery, critical, automation, communications, imports and research. Remove media from the general worker only after confirming the dedicated consumer is ready.

Check worker-specific health probes when changing hostnames. Verify active queues, oldest due work and database connection counts. Increase concurrency one pool at a time. Queue separation alone does not impose tenant fairness or CPU isolation. No autoscaling or noisy-neighbor guarantee is established.
