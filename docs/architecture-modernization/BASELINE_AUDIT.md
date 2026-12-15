# Baseline audit

Base commit 7878caa plus a dirty working tree, including local migrations 0054?0058 and new portal, industry and agent modules. Reproducing the run from the base commit alone will omit these. The inventory scans backend Python ASTs. There are 63 frontend page files. Manual review has concentrated on authentication, events, commerce, booking and the market feed. The inventory cannot establish authorization or performance of every route.

Evidence includes a Google callback returning two JWTs in the URL, caller-supplied event references stored without ownership checks, floating-point payment conversion and a polling cursor that can repeat the same 200 rows. The implementation ledger tracks these independently. No production deployment or live provider verification was performed.
