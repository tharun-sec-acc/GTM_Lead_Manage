# Authorization

Route dependencies under app/auth/dependencies.py resolve identity, tenant, role and permissions. An authenticated tenant selection is insufficient for resource access. Query by organization and resource ID together. Customer event ingestion validates lead, contact, campaign and workflow references. Delivery inspection and dead-letter replay require administrator role. Replay additionally requires a signed-in user and writes an audit entry.

Approval decisions require a manager. A repeated decision returns the original gate result. Review all remaining routes for object scope, data-scope filters and administrative access before launch.
