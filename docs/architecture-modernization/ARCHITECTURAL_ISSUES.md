# Architectural Issues Identified

## Critical Issues

### 1. Circular Dependencies (High Severity)
The dependency map reveals extensive circular dependencies across multiple modules:
- **advertising ↔ conversations**: Direct circular dependency
- **ai ↔ bedrock ↔ company_intelligence**: Complex circular chain through AI providers
- **models ↔ auth ↔ ai ↔ market_intelligence**: Core models depend on auth, which depends on AI, which depends on market intelligence, which depends back on models
- **company_intelligence ↔ tasks**: Research orchestration tightly coupled with task scheduling
- **events ↔ customers ↔ renewals**: Event system creates tight coupling with customer and renewal modules
- **telephony ↔ customer ↔ conversations**: Communication modules have bidirectional dependencies

**Impact**: These cycles make the codebase hard to test, refactor, and maintain. They can cause import errors and make it difficult to reason about data flow.

**Recommendation**: Implement dependency inversion and event-driven architecture to break these cycles. Use the existing event system more extensively for cross-module communication.

### 2. Centralized Models Module (Medium Severity)
The `models.py` file (22KB) is imported by 20+ modules, creating a god object pattern.
- Modules: admin, advertising, agents, analytics, auth, automation, booking, commerce, company_intelligence, compliance, connectors, conversations, crm, customer, customers, deal_rooms, deliverability, developer, events, followup_api, google_workspace, imports, industries, landing, linkedin, market_intelligence, market_suggestions, meetings, meta, microsoft_graph, models, observability, ocr, outreach_access, portals, product_research, products, projects, prospecting, public_tracking, rate_limit, renewals, reply_actions, reply_sync, search, security_utils, signals, storage, studio, tasks, telemetry, telephony, tenant_integrations, tracing, twilio, vonage, zoho

**Impact**: Changes to shared models require coordination across many modules. Risk of merge conflicts and unintended side effects.

**Recommendation**: Consider splitting models into domain-specific modules (CRM models, commerce models, etc.) while maintaining backward compatibility.

### 3. Bedrock Module Complexity (Medium Severity)
The `bedrock.py` file (45KB) is a monolithic AI integration module that is imported by 15+ modules.
- Contains: Bedrock client, AI service, model routing, prompt management, token accounting
- Dependencies: ai, company_intelligence, config, email_templates, models, products

**Impact**: AI concerns are spread across the codebase. Difficult to swap AI providers or update model configurations.

**Recommendation**: The existing `app/ai/service.py` should be the single entry point for all AI operations. Refactor bedrock.py to be an implementation detail of the AI service.

### 4. Task Module Centralization (Medium Severity)
The `tasks.py` file (18KB) contains all Celery task definitions and is imported by 20+ modules.
- Contains: Task routing, beat schedule, telemetry instrumentation
- Many modules import `celery_app` from tasks.py

**Impact**: Task definitions are centralized, making it difficult to add new task types without modifying the central file.

**Recommendation**: Consider moving task definitions to their respective domain modules while keeping the Celery app configuration centralized.

## Security Issues

### 5. Tenant Isolation Gaps (High Severity)
- **PostgreSQL RLS not fully implemented**: The `test_postgres_tenancy.py` test is skipped, indicating RLS policies may not be active in all environments
- **Application-level filtering only**: Tenant isolation relies on application-level `organization_id` filters rather than database-level RLS
- **Background jobs**: Some background jobs may not properly reconstruct tenant context

**Impact**: Risk of cross-tenant data leakage if application-level filters are bypassed or forgotten.

**Recommendation**: Implement PostgreSQL Row-Level Security (RLS) as defense in depth. Ensure all background jobs explicitly bind tenant context.

### 6. Authentication Cookie Handling (Medium Severity)
- **Google OAuth callback**: Processes tokens in URL fragments (previously noted)
- **Cookie domain**: Uses `settings.cookie_domain` which may not be configured correctly in all environments
- **SameSite**: Uses `settings.cookie_samesite` which should be verified for production

**Impact**: Potential for session fixation or CSRF if cookie configuration is incorrect.

**Recommendation**: Verify cookie settings in production. Consider implementing additional CSRF protection for state-changing requests.

### 7. Provider Credential Storage (Medium Severity)
- **Encryption at rest**: Some provider credentials may not be encrypted
- **Key rotation**: No evidence of key rotation strategy
- **Secret exposure**: Need to verify that secrets are not exposed in logs or API responses

**Impact**: Risk of credential compromise if encryption is insufficient or keys are not rotated.

**Recommendation**: Audit all provider credential storage. Implement encryption at rest with key versioning and rotation.

## Performance Issues

### 8. N+1 Query Patterns (Medium Severity)
- **CRM queries**: Some CRM endpoints may have N+1 query patterns
- **Customer context**: Customer timeline aggregation may perform multiple queries
- **Search**: Global search may not be optimized for large datasets

**Impact**: Slow page loads and database performance degradation under load.

**Recommendation**: Profile query patterns. Implement eager loading, query batching, and database indexes where needed.

### 9. SSE Polling Inefficiency (Medium Severity)
- **Event polling**: SSE endpoint polls the event table with fixed page size
- **Cursor management**: Can repeat the same 200 rows
- **Database load**: High-frequency polling may strain database

**Impact**: Inefficient real-time updates and potential database performance issues.

**Recommendation**: Implement deterministic continuation cursors. Consider Redis Pub/Sub for lower latency notifications.

### 10. Unbounded Queries (Medium Severity)
- **Event ingestion**: May not have proper pagination limits
- **Admin endpoints**: Some admin endpoints may return unbounded result sets
- **Search**: Search results may not be properly limited

**Impact**: Memory issues and slow responses for large datasets.

**Recommendation**: Audit all endpoints for pagination. Implement cursor-based pagination for large datasets.

## Maintainability Issues

### 11. Duplicate Business Logic (Medium Severity)
- **Email sending**: Logic spread across mailer.py, email_sender.py, email_provider.py
- **Customer context**: Context building logic may be duplicated
- **Permission checks**: Role checks may be inconsistent across modules

**Impact**: Inconsistent behavior and difficulty maintaining business rules.

**Recommendation**: Consolidate duplicate logic into shared services. Ensure consistent permission checks.

### 12. Large Route Files (Low Severity)
- **main.py**: 57KB with 23 route registrations
- **followup_api.py**: 89KB with 43 routes
- **admin/routes.py**: 887 lines with 22 routes

**Impact**: Difficult to navigate and maintain large route files.

**Recommendation**: Consider splitting large route files into domain-specific routers.

## Scalability Issues

### 13. Celery Queue Configuration (Medium Severity)
- **Queue routing**: Workload-based routing exists but may need refinement
- **Worker pools**: No evidence of independent worker pools for different workloads
- **Resource limits**: No evidence of worker memory or concurrency limits

**Impact**: Heavy workloads (AI, media processing) may starve critical operations.

**Recommendation**: Implement independent worker pools with resource limits. Add queue monitoring and alerting.

### 14. Database Connection Pooling (Medium Severity)
- **Pool configuration**: Basic pool settings (pool_pre_ping, pool_recycle)
- **Connection limits**: No evidence of per-worker connection limits
- **PgBouncer**: Not evaluated for connection pooling

**Impact**: Potential connection exhaustion under high load.

**Recommendation**: Evaluate PgBouncer for production. Implement connection pool monitoring.

### 15. Redis Usage (Low Severity)
- **Cache vs broker**: Redis used for both caching and task broker
- **Eviction policy**: No evidence of separate eviction policies
- **Memory limits**: No evidence of Redis memory limits

**Impact**: Cache eviction could affect task broker reliability.

**Recommendation**: Consider separating Redis instances for cache and broker in production.

## Documentation Issues

### 16. Missing Architecture Documentation (Low Severity)
- **Domain boundaries**: No explicit documentation of domain ownership
- **Event catalog**: No comprehensive event catalog
- **API contracts**: No formal API contract documentation

**Impact**: Difficult for new developers to understand the system.

**Recommendation**: Create comprehensive architecture documentation in Phase 7.

## Summary

### Critical Issues Requiring Immediate Attention
1. Circular dependencies (44 cycles identified)
2. Tenant isolation gaps (RLS not fully implemented)
3. SSE polling inefficiency

### High Priority Issues
4. Centralized models module
5. Bedrock module complexity
6. Task module centralization
7. Authentication cookie handling
8. Provider credential storage
9. N+1 query patterns
10. Unbounded queries

### Medium Priority Issues
11. Duplicate business logic
12. Large route files
13. Celery queue configuration
14. Database connection pooling
15. Redis usage

### Low Priority Issues
16. Missing architecture documentation

## Next Steps
Proceed to Phase 1: Production correctness, security and tenant isolation hardening, focusing on:
- Tenant isolation (RLS implementation)
- Authentication hardening
- Provider credential security
- Financial correctness
- SSRF and file security
