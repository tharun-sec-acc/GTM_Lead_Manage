# Customer event delivery

```mermaid
sequenceDiagram
    participant Producer
    participant DB as PostgreSQL
    participant Dispatcher
    participant Broker as Redis
    participant Worker
    Producer->>DB: Insert customer event and eligible delivery together
    Dispatcher->>DB: Lock due rows and commit leases
    Dispatcher->>Broker: Publish event ID and lease
    Broker->>Worker: Deliver task
    Worker->>DB: Lock and match lease, resolve organization and event
    Worker->>DB: Commit local execution and done receipt together
```

The ORM insert hook covers customer events with a lead except simulator events. Raw SQL and unrelated business writes do not implicitly create deliveries. The row doubles as a receipt for one workflow consumer. Existing historical events are not backfilled.

A pass claims at most 50 rows with SKIP LOCKED. After five minutes an uncompleted lease can be reclaimed. Failure schedules exponential delay plus up to three seconds of jitter. Eight attempts lead to dead-letter state. A stale worker cannot consume a replaced lease. A dead letter can be retried by an authenticated workspace administrator. Delivery is at least once. Ordering by aggregate, separate receipts for multiple consumers and archival remain open.
