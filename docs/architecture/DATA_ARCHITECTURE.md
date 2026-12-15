# Data architecture

PostgreSQL holds leads, memberships, customer events, workflow deliveries and workflow executions. Redis broker messages contain event and lease IDs. Losing a broker message leaves a recoverable database lease. Attachments are referenced by a database key and can require separate restoration.

Revision 0059 adds a partial unique index on nonempty organization and request keys plus workflow_deliveries. Revision 0060 adds an organization, creation time and event ID index. Existing deployments must inspect duplicate keys first. See [deployment](../operations/DEPLOYMENT_GUIDE.md).
