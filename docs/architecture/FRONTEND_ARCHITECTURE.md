# Frontend

The app router serves 63 page files in the audited tree. API configuration defaults to the same-origin Next proxy. AuthProvider initializes with /auth/me and cookie refresh. The Google callback discards old fragments before verifying the cookie.

Use credentialed requests when configuring a separate API origin. Check browser cookie policy and CORS on that origin. Prefer fetchWithAuth for tenant-aware calls. The live-event hook uses a fetch stream and cursor recovery. Application-wide request deduplication and bundle profiling remain open.
