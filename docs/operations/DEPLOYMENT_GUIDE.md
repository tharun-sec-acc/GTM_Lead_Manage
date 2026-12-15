# Deployment guide

These steps are for an isolated staging environment. No live deployment was performed.

1. Verify source completeness. Revisions 0059 and 0060 depend on 0058. In the audited workspace 0054?0058, several model files and a migration environment edit were already outside Git. Preserve and review that work before creating a release. A checkout lacking these prerequisites cannot migrate.
2. Back up database and objects. Test restoration. Check for duplicate nonempty customer_events request keys with the privileged migration role.

```sql
SELECT organization_id, count(*) AS conflicting_groups
FROM (
    SELECT organization_id, idempotency_key
    FROM customer_events
    WHERE idempotency_key <> ''
    GROUP BY organization_id, idempotency_key
    HAVING count(*) > 1
) conflicts
GROUP BY organization_id;
```

3. Resolve any collisions using business evidence. Do not delete history automatically. Schedule index creation in a maintenance window because writes can block. Run `alembic heads`, `alembic upgrade head` and `alembic check` from backend.
4. Install consumers for all queues before switching producers. Coordinate the API, web and worker upgrade to avoid mixed idempotency formats. Run one Beat. Verify an import and a synthetic event. Enable workflow enrollment per reviewed trigger.
5. Apply [RLS](../architecture-modernization/OPERATIONS.md) only after checking direct readers and runtime role privileges. The production Compose administrator role is unsuitable evidence for tenant enforcement.
6. If rollback is necessary, stop producers, drain and reconcile deliveries, back up receipts and roll back the application together. Revision 0059 refuses downgrade with outstanding deliveries. A downgrade removes completed receipts. Restore from a verified backup when historical receipts are required.
