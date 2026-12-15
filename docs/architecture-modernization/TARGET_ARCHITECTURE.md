# Target architecture

Keep one FastAPI application. Each domain owns its writes and exports application services. Persist versioned integration events in the same PostgreSQL transaction as the change. Dispatch by lease and record consumer receipts before acknowledging work. Keep external effects behind provider adapters with idempotency and reconciliation. Separate media, research, messaging and critical queues. Give projections replay cursors and observable lag. See [rollout sequencing](../architecture-rollout.md) for verification gates.
