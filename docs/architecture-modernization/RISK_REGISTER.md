# Release risks

| Risk | Release gate |
|---|---|
| Historical records from multiple workspaces | Audit ownership before enabling the feed |
| Incomplete tenant coverage | Verify runtime role and worker context on reused connections |
| Payment reconciliation mismatch | Compare stored amount and currency with captured payment and refund records |
| Duplicate or lost workflow actions | Exercise crash recovery and redelivery |
| Unproven recovery | Restore a backup independently and measure elapsed time and lost writes |
| External provider readiness | Record verified scopes, sandbox results and approved live checks separately |
