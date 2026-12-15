# Workflow execution

An active workflow must explicitly set trigger_config.customer_events_enabled to true and match the event type or event_ingested. Review the trigger permissions before opting in. A caller-supplied event is not independent evidence of payment, consent or identity.

Automatic local actions are restricted to task creation, score changes and lifecycle updates. Other actions pause. Each delay stores its current node and next_step_at. Beat checks up to 50 due executions every 30 seconds. Workers lock the execution, validate ownership and compare the graph hash before proceeding. Editing the graph can pause an existing run. Legacy runs without a hash need individual review. Graph hashes detect changes but do not preserve historical definitions.

Manual execution still uses the original engine, including separate HTTP actions. Do not assume outbound effects have durable delivery or deduplication.
