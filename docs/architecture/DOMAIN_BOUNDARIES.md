# Domain ownership

| Owner under backend/app | Responsibilities | Boundary under review |
|---|---|---|
| auth, admin, tenant_integrations | Membership, access, provider credentials | Revocation and explicit permission checks |
| customer, customers, crm, prospecting | Identity, account history, support and pipeline | Lead and contact ownership remains shared |
| conversations, telephony, mailer | Channel state and delivery | Provider reconciliation and consent |
| advertising, landing, market_intelligence | Acquisition and signal capture | Global feed needs historical separation |
| commerce, billing | Customer sales and platform subscriptions respectively | Preserve independent provider accounts |
| events, automation | Event records, delivery and executions | Delivery invokes an automation application service |
| projects, renewals, portals | Fulfillment and access | Verify resource-specific authorization |
| ai, agents, company_intelligence | Models, research and candidate actions | Separate provider authority from generated content |
| analytics, observability | Product measurements and operational signals | Read-only projections and metric cardinality |

This ownership map guides incremental changes. Current cross-imports are listed in the [inventory](../architecture-modernization/DEPENDENCY_MAP.md).
