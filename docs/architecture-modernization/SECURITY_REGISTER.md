# Security register

AUTH-01 covers tokens exposed to browser history and JavaScript. TEN-01 covers tenant-owned event references. TEN-02 covers database enforcement and worker context. FEED-01 covers historical shared records. See the ledger for verification.

Treat organization rows and memberships as identity control data. Tenant-owned records require an authenticated organization and scoped reads and writes. Global catalogs require privileged writers. Public booking and portal tokens must resolve an owner before any dependent lookup. Operational queues require scoped worker claims. Administrative access must be audited. This is a target policy. Table-by-table classification remains open.
