# Disaster recovery

Quiesce writers and scheduled jobs. Record the last known committed business operation. Restore PostgreSQL into a separate instance and recover the matching object versions. Check migration revision and tenant policies before giving application users access.

Start read paths first. Compare paid invoices, provider IDs, pending workflows and delivery receipts against external evidence. Restore workers with sending disabled until duplicate exposure is reviewed. Record recovery time and the gap between recovered state and the last known write. Rehearse continuous WAL recovery separately.
