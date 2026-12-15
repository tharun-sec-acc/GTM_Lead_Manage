# Security response

For suspected session exposure, use account-wide logout and inspect logout_all audit records. Revoke provider grants separately. Remove compromised keys before rotation and repeat read-only verification. Investigate membership changes and cross-tenant failures using controlled access.

For a suspected feed ownership issue, clear the production owner and restart API and workers together. Preserve historical source, watchlist, alert and subscription data for review. Validate missing-context denial under the actual runtime role after any database change.
