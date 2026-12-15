# Backend dependency map

Static absolute imports include function-local and type-only imports. Relative imports and dynamic loading are excluded. Route decorators and calls named commit are review indicators. Cycles below describe module groups, which can include valid lazy imports.

| Module | Files | Routes | Commit calls | Imports |
|---|---:|---:|---:|---|
| __init__ | 1 | 0 | 0 |  |
| admin | 4 | 22 | 9 | auth, commerce, company_intelligence, config, conversations, crm, customers, database, google_workspace, microsoft_graph, models, projects, search, studio, tasks, zoho |
| advertising | 6 | 29 | 25 | auth, commerce, config, conversations, crm, database, models, studio, tenant_integrations |
| agents | 7 | 22 | 11 | auth, crm, customers, database, models |
| ai | 2 | 0 | 0 | auth, bedrock, config, observability, studio |
| analytics | 6 | 15 | 3 | advertising, auth, commerce, conversations, crm, customers, database, meetings, models, telephony |
| apollo | 1 | 0 | 0 | config |
| attachments | 1 | 5 | 2 | auth, database, mailbox, models, outreach_access, storage |
| auth | 11 | 31 | 22 | billing, config, database, models, observability, rate_limit, zoho |
| automation | 5 | 16 | 7 | auth, conversations, crm, customers, database, models, observability, security_utils |
| bedrock | 1 | 0 | 0 | ai, company_intelligence, config, email_templates, models, products |
| billing | 7 | 8 | 9 | auth, commerce, config, database |
| booking | 17 | 16 | 10 | auth, config, database, google_workspace, meetings, microsoft_graph, models, zoho |
| calendar_utils | 1 | 0 | 0 |  |
| commerce | 5 | 29 | 19 | auth, config, crm, database, observability, tenant_integrations |
| company_intelligence | 24 | 21 | 7 | ai, auth, config, database, events, models, observability, products, tasks, zoho |
| compliance | 5 | 5 | 3 | auth, database, models |
| config | 1 | 0 | 0 |  |
| connectors | 5 | 10 | 5 | auth, database, events, models |
| conversations | 6 | 28 | 25 | advertising, ai, auth, config, crm, customer, database, email_sender, events, models, storage, telephony |
| crm | 6 | 51 | 34 | auth, database, models |
| customer | 5 | 23 | 13 | ai, auth, conversations, crm, database, models, telephony |
| customers | 4 | 35 | 18 | auth, commerce, crm, database, email_sender, events, models, projects, studio |
| database | 1 | 0 | 0 | config |
| deal_rooms | 4 | 8 | 5 | auth, database, models |
| deliverability | 4 | 4 | 2 | auth, database, models |
| developer | 6 | 5 | 4 | auth, database |
| email_accounts_api | 1 | 9 | 4 | auth, config, database, email_provider, email_sender |
| email_provider | 1 | 0 | 0 | auth, config, reply_sync |
| email_sender | 1 | 0 | 5 | auth, billing, config |
| email_templates | 1 | 9 | 3 | auth, database, models |
| events | 5 | 7 | 3 | auth, automation, commerce, crm, customers, database, deal_rooms, models, projects, renewals |
| followup_api | 1 | 43 | 30 | ai, auth, bedrock, company_intelligence, config, database, email_provider, mail_suppressions, mailbox, mailer, models, outreach_access, reply_actions, reply_sync |
| google_workspace | 1 | 5 | 4 | calendar_utils, config, database, models |
| imports | 1 | 0 | 0 | models |
| industries | 5 | 6 | 3 | auth, crm, database |
| landing | 5 | 12 | 6 | advertising, auth, config, database, models |
| linkedin | 6 | 8 | 4 | auth, config, database |
| mail_suppressions | 1 | 0 | 0 | models |
| mailbox | 1 | 0 | 0 | bedrock, config, models, reply_actions |
| mailer | 1 | 0 | 0 | auth, config, database, email_provider, mail_suppressions, mailbox, models, storage |
| main | 1 | 23 | 9 | admin, advertising, agents, analytics, apollo, attachments, auth, automation, billing, booking, commerce, company_intelligence, compliance, config, connectors, conversations, crm, customer, customers, database, deal_rooms, deliverability, developer, email_accounts_api, email_templates, events, followup_api, google_workspace, imports, industries, landing, linkedin, market_intelligence, market_suggestions, meetings, meta, microsoft_graph, models, ocr, portals, product_research, products, projects, prospecting, public_tracking, renewals, security_utils, signals, studio, telemetry, telephony, tenant_integrations, tracing, twilio, zoho |
| market_intelligence | 14 | 24 | 25 | ai, auth, company_intelligence, config, database, models, security_utils |
| market_suggestions | 3 | 5 | 3 | auth, bedrock, company_intelligence, config, database, models, products |
| meetings | 13 | 13 | 11 | ai, auth, config, database, google_workspace, microsoft_graph, models, zoho |
| meta | 6 | 7 | 5 | auth, config, conversations, database |
| microsoft_graph | 1 | 5 | 5 | calendar_utils, config, database, models |
| models | 1 | 0 | 0 | auth, booking, database, market_intelligence, meetings, zoho |
| observability | 5 | 0 | 0 |  |
| ocr | 3 | 8 | 4 | auth, crm, database, models, security_utils, studio |
| outreach_access | 1 | 0 | 0 | auth, models |
| portals | 6 | 23 | 16 | auth, commerce, config, customers, database, models, projects |
| product_research | 1 | 9 | 3 | ai, auth, company_intelligence, database, models, products |
| products | 1 | 21 | 9 | auth, company_intelligence, database, models, storage |
| projects | 4 | 11 | 8 | auth, crm, database, studio |
| prospecting | 5 | 15 | 6 | auth, config, crm, database, models |
| public_tracking | 1 | 4 | 3 | config, database, mailbox, models |
| rate_limit | 1 | 0 | 0 | config |
| renewals | 4 | 11 | 5 | auth, commerce, customers, database, events, models |
| reply_actions | 1 | 0 | 0 | mail_suppressions, models |
| reply_sync | 1 | 0 | 1 | auth, bedrock, mail_suppressions, models, reply_actions |
| search | 3 | 0 | 0 | advertising, commerce, conversations, crm, customer, customers, models, projects, studio, telephony |
| security_utils | 1 | 0 | 0 |  |
| signals | 5 | 15 | 9 | auth, commerce, config, crm, database, models |
| storage | 1 | 0 | 0 |  |
| studio | 5 | 27 | 12 | auth, conversations, database, models, tenant_integrations |
| tasks | 1 | 0 | 0 | ai, auth, bedrock, booking, company_intelligence, config, database, email_provider, imports, mailbox, mailer, market_intelligence, market_suggestions, meetings, models, observability, reply_actions, telemetry, telephony, zoho |
| telemetry | 1 | 0 | 0 | config |
| telephony | 19 | 49 | 55 | ai, auth, commerce, config, conversations, crm, customer, database, events, models, observability, studio, tasks, tenant_integrations, twilio, vonage |
| tenant_integrations | 3 | 7 | 4 | auth, config, conversations, database, studio, vonage |
| tracing | 1 | 0 | 0 | observability |
| twilio | 5 | 5 | 4 | auth, config, database |
| vonage | 2 | 0 | 0 |  |
| zoho | 8 | 16 | 11 | auth, booking, company_intelligence, config, database, meetings, models |

## Representative cycles

- advertising -> conversations -> advertising
- ai -> bedrock -> ai
- ai -> company_intelligence -> bedrock -> ai
- ai -> conversations -> automation -> events -> company_intelligence -> bedrock -> ai
- ai -> customer -> conversations -> automation -> events -> company_intelligence -> bedrock -> ai
- models -> auth -> ai -> market_intelligence -> models
- models -> automation -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> bedrock -> ai -> market_intelligence -> models
- booking -> models -> booking
- booking -> tasks -> company_intelligence -> bedrock -> ai -> market_intelligence -> models -> booking
- booking -> zoho -> auth -> ai -> market_intelligence -> models -> booking
- models -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> conversations -> automation -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> crm -> automation -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> customer -> conversations -> automation -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> customers -> automation -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> deal_rooms -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- models -> email_templates -> bedrock -> ai -> market_intelligence -> models
- models -> events -> company_intelligence -> bedrock -> ai -> market_intelligence -> models
- meetings -> models -> google_workspace -> meetings
- meetings -> tasks -> company_intelligence -> bedrock -> ai -> market_intelligence -> models -> google_workspace -> meetings
- meetings -> zoho -> auth -> ai -> market_intelligence -> models -> google_workspace -> meetings
- company_intelligence -> bedrock -> ai -> market_intelligence -> models -> imports -> tasks -> company_intelligence
- company_intelligence -> market_intelligence -> models -> imports -> tasks -> company_intelligence
- company_intelligence -> market_suggestions -> tasks -> company_intelligence
- company_intelligence -> products -> bedrock -> ai -> market_intelligence -> models -> imports -> tasks -> company_intelligence
- company_intelligence -> tasks -> company_intelligence
- company_intelligence -> zoho -> auth -> ai -> market_intelligence -> models -> imports -> tasks -> company_intelligence
- automation -> events -> conversations -> automation
- conversations -> customer -> conversations
- conversations -> studio -> ai -> market_intelligence -> models -> imports -> tasks -> telephony -> conversations
- conversations -> telephony -> conversations
- conversations -> tenant_integrations -> commerce -> billing -> auth -> ai -> market_intelligence -> models -> imports -> tasks -> telephony -> conversations
- customers -> events -> customers
- customers -> renewals -> events -> customers
- events -> renewals -> events
- telephony -> customer -> telephony
- telephony -> tasks -> telephony
- market_intelligence -> models -> market_intelligence
- billing -> auth -> billing
- studio -> tenant_integrations -> studio
- auth -> models -> zoho -> auth
- auth -> zoho -> auth
- zoho -> models -> zoho
