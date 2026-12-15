# Worker architecture

The queue map in backend/app/tasks.py is authoritative. The default worker consumes legacy celery plus critical, communications, imports, research, media and automation. Beat is a scheduler. Run one scheduler per deployment.

Workers use late acknowledgments and prefetch one. These options do not make external side effects idempotent. The event consumer uses a database lease. Several older tasks use different recovery mechanisms. See [scaling](../operations/SCALING_GUIDE.md) before dedicating pools.
