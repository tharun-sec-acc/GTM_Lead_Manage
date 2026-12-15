# Tenant isolation

The active organization comes from verified membership. Explicit unauthorized organization selections fail with 403 for ordinary users. The API sets a transaction-local PostgreSQL variable through app/tenancy.py. New transactions on that session reapply it. A different tenant requires a fresh session. Delivery workers derive ownership from a locked database record and recheck the event and lead.

Only customer_events has an opt-in policy in scripts/customer_events_rls.sql. Execute the [pilot procedure](../architecture-modernization/OPERATIONS.md) before relying on it. Native database owner, superuser, worker and administrative privileges need independent review. Files and Redis do not inherit SQL policies.
