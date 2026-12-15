# Authentication

Password login and Google OIDC set access and refresh cookies. The Google callback accepts a local return path. The frontend verifies /auth/me using credentials and removes the old localStorage bearer key. Existing API bearer clients retain token responses.

Refresh checks current user, organization, membership, epoch and revoked JTI. Token rotation commits revocation before issuing replacement cookies. POST /auth/logout ends the presented session. POST /auth/logout-all increments the account epoch and clears cookies. This is account-wide revocation. A session-device inventory and refresh family tracking remain open.
