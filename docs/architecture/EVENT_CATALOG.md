# Event catalog

The workflow envelope is version 1 and references customer_events by event_id and organization_id. The referenced event contains event_name, event_time, actor, resource references, source, correlation ID and properties. Treat properties as untrusted business data. Avoid putting secrets in them.

| Event name | Producer | Identity |
|---|---|---|
| message.received | conversations/service.py | Provider message reference where available |
| call.completed, call.missed | telephony/call_engine.py | Provider call or internal call ID |
| call.facts_extracted | telephony/recording_pipeline.py | Call ID |
| lead_captured | connectors/service.py | Connector lead capture |
| User-specified names | events/routes.py | Optional tenant request key |

This list describes observed producers. There is no automatic deal-to-payment or payment-to-project integration implied by these events.
