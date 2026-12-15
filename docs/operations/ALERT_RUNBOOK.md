# Workflow alerts

**WorkflowDeadLetters**. Identify the affected workspace through restricted database operations. In its administrator session inspect GET /api/events/deliveries?state=dead. Check the failure class, active workspace, event ownership and graph. Confirm no irreversible effect needs reconciliation. POST /api/events/deliveries/{event_id}/replay accepts only dead letters. Confirm a replay audit entry and one completed receipt.

**WorkflowDeliveryOverdue**. Check Beat scheduling and a consumer for critical and automation. Inspect the oldest due_at and leased count. Repair broker connectivity or worker capacity. Allow leases to expire naturally before intervening.

**WorkflowDeliveryTelemetryMissing**. Check the legacy celery consumer, Redis access, PostgreSQL permissions, exporter configuration and collector. Verify fresh samples after remediation. An absent chart cannot establish zero backlog.
