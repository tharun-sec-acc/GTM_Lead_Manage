# Decisions

- Use a disposable PostgreSQL instance and synthetic data for migration and isolation checks. Keep production untouched.
- Preserve API token responses for existing API clients. Browser OAuth should redirect with a local destination only.
- Keep the legacy feed single-owner pending a historical data audit. Per-tenant subscriptions do not establish ownership of the underlying feed.
- Keep the modular monolith and measure queue delay and database pressure before introducing separate services.
