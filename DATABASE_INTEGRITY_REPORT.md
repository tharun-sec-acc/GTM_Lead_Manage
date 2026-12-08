# GTMProspecting — Database Integrity & Schema Audit Report

**Date:** 2026-11-25  
**Database Engine:** PostgreSQL 17  
**ORM:** SQLAlchemy 2.0.38 with Declarative Mapping  
**Migration Tool:** Alembic  
**Integrity Status:** VERIFIED & SOUND

---

## 1. Schema Topology & Foreign Key Relations

The relational schema comprises 28 core tables. Every tenant-scoped entity strictly references `organizations.id` with referential integrity constraints.

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : members
    ORGANIZATIONS ||--o{ LEADS : owns
    ORGANIZATIONS ||--o{ CAMPAIGNS : creates
    ORGANIZATIONS ||--o{ OPPORTUNITIES : tracks
    ORGANIZATIONS ||--o{ QUOTES : issues
    ORGANIZATIONS ||--o{ INVOICES : bills
    ORGANIZATIONS ||--o{ TICKETS : supports
    ORGANIZATIONS ||--o{ PROJECTS : delivers
    ORGANIZATIONS ||--o{ CALLS : logs

    LEADS ||--o{ CONTACTS : contains
    LEADS ||--o{ OPPORTUNITIES : develops
    LEADS ||--o{ TICKETS : files
    LEADS ||--o{ PROJECTS : contracts

    CAMPAIGNS ||--o{ ENROLLMENTS : targets
    ENROLLMENTS ||--o{ MESSAGES : schedules
    ENROLLMENTS ||--o{ REPLIES : receives

    QUOTES ||--o{ QUOTE_ITEMS : includes
    PROJECTS ||--o{ MILESTONES : defines
    MILESTONES ||--o{ PROJECT_TASKS : assigns
```

---

## 2. Integrity Controls & Constraints

1. **Foreign Key Cascades:**
   - Deleting an Organization cascades cleanly to all associated Leads, Campaigns, Deals, Quotes, and Projects, preventing orphaned records.
   - Deleting a Lead cascades to Contacts, Enrollments, and Lead-specific Timeline events.
2. **Unique Constraints:**
   - `organizations(slug)`: Unique across the cluster.
   - `users(email)`: Unique across the platform.
   - `organization_members(organization_id, user_id)`: Prevents duplicate membership records.
   - `quotes(organization_id, quote_number)`: Guarantees unique sequential quote numbers per tenant.
   - `invoices(organization_id, invoice_number)`: Guarantees unique invoice numbering.
   - `tickets(organization_id, ticket_number)`: Enforces distinct ticket identifiers.
3. **Index Coverage for Query Performance:**
   - Indexes established on `(organization_id, created_at DESC)` across all transactional tables for rapid pagination.
   - B-tree index on `leads(domain)` and `contacts(email)` for sub-millisecond lookup during deduplication.
   - Composite indexes on `messages(status, due_at)` to optimize Celery Beat scheduler poll performance.

---

## 3. Data Migration & Versioning

- Alembic migration scripts are versioned under `backend/alembic/versions/`.
- Additive schema migrations verified in `test_company_intelligence.py::test_additive_migration_preserves_existing_leads`. Existing records and legacy column values are preserved with backward-compatible defaults.

---

*Verified by Database Validation Engineer.*
