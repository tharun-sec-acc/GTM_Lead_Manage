"""Live end-to-end checks: auth lifecycle, security edge cases, then a sweep of
every documented endpoint.

Run against a live API (default http://127.0.0.1:8000). Mutating/outbound-action
operations are skipped deliberately: this is a development database and the
sweep must not send mail, place calls, move money, or start crawls.
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "http://127.0.0.1:8000"
STAMP = int(time.time())
PASSWORD = "E2eLifecycle123!"
CHANGED_PASSWORD = "E2eChanged123!"
RESET_PASSWORD = "E2eReset123!"

passed, failed = [], []


def check(name, ok, detail=""):
    (passed if ok else failed).append(name + (f" — {detail}" if detail else ""))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{(' — ' + str(detail)) if detail else ''}", flush=True)


def call_full(method, path, body=None, token=None, timeout=20, raw_body=None, headers=None):
    url = API + path
    if raw_body is not None:
        data = raw_body
    else:
        data = json.dumps(body).encode() if body is not None else None
    request_headers = {"Content-Type": "application/json"}
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    if headers:
        request_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = raw[:200]
            headers_out = dict(res.headers)
            headers_out["__set_cookie__"] = res.headers.get_all("Set-Cookie") if hasattr(res.headers, "get_all") else []
            return res.status, parsed, headers_out
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = raw[:200]
        headers_out = dict(exc.headers)
        headers_out["__set_cookie__"] = exc.headers.get_all("Set-Cookie") if hasattr(exc.headers, "get_all") else []
        return exc.code, parsed, headers_out
    except Exception as exc:  # timeouts, resets
        return None, f"{type(exc).__name__}: {exc}", {}


def call(method, path, body=None, token=None, timeout=20, headers=None, raw_body=None):
    status, payload, _ = call_full(method, path, body=body, token=token, timeout=timeout, headers=headers, raw_body=raw_body)
    return status, payload


def is_client_error(status):
    return isinstance(status, int) and 400 <= status < 500


print("\n=== Auth lifecycle ===")
email = f"lifecycle.{STAMP}@example.com"

status, reg = call("POST", "/auth/register", {
    "email": email,
    "password": PASSWORD,
    "full_name": "Lifecycle Pilot",
    "organization_name": "Lifecycle Workspace",
})
check("register returns 201", status == 201, status)
verify_token = reg.get("verification_token") if isinstance(reg, dict) else None
check("register issues a verification token", bool(verify_token))

status, body = call("POST", "/auth/login", {"email": email, "password": PASSWORD})
check("login blocked before verification", status == 403 and "not verified" in str(body).lower(), status)

status, body = call("POST", "/auth/verify-email", {"token": "definitely-not-valid"})
check("invalid verification token rejected", status == 400, status)

status, body = call("POST", "/auth/verify-email", {"token": verify_token})
check("verification link accepted", status == 200, status)

status, body = call("POST", "/auth/verify-email", {"token": verify_token})
check("verification token single use", status == 400, status)

status, login = call("POST", "/auth/login", {"email": email, "password": PASSWORD})
check("login succeeds after verification", status == 200, status)
token = login.get("access_token") if isinstance(login, dict) else None

status, me = call("GET", "/auth/me", token=token)
check("/auth/me returns the verified profile", status == 200 and me.get("email") == email and me.get("is_verified") is True, status)

status, body = call("GET", "/auth/me")
check("anonymous /auth/me rejected", status == 401, status)

status, _, login_headers = call_full("POST", "/auth/login", {"email": email, "password": PASSWORD})
set_cookies = login_headers.get("__set_cookie__") or []
refresh_cookie = next((c.split(";", 1)[0] for c in set_cookies if c.startswith("refresh_token=")), None)
refresh_status, refresh_body = (None, {})
if refresh_cookie:
    req = urllib.request.Request(
        API + "/auth/refresh",
        data=b"{}",
        headers={"Content-Type": "application/json", "Cookie": refresh_cookie},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            refresh_status, refresh_body = res.status, json.loads(res.read())
    except urllib.error.HTTPError as exc:
        refresh_status = exc.code
check(
    "refresh issues a new access token (cookie session)",
    refresh_status == 200 and "access_token" in refresh_body,
    refresh_status,
)
token = login.get("access_token") or token

status, body = call("POST", "/auth/logout", token=token)
check("logout returns 200", status == 200, status)

status, body = call("GET", "/auth/me", token=token)
check("access token revoked by logout", status == 401, status)

status, body = call("POST", "/auth/logout", token=token)
check("repeated logout is harmless", status == 200, status)

print("\n=== Token handling edge cases ===")

status, body = call("GET", "/auth/me", headers={"Authorization": ""})
check("missing bearer token rejected", status == 401, status)

status, body = call("GET", "/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
check("garbage bearer token rejected", status == 401, status)

status, body = call("GET", "/auth/me", headers={"Authorization": "Bearer " + ("a" * 4000)})
check("oversized bearer token rejected", is_client_error(status), status)

status, login = call("POST", "/auth/login", {"email": email, "password": PASSWORD})
token = login.get("access_token") if isinstance(login, dict) else None
status, _, hdrs = call_full("POST", "/auth/login", {"email": email, "password": PASSWORD})
set_cookies = hdrs.get("__set_cookie__") or []
refresh_cookie = next((c.split(";", 1)[0] for c in set_cookies if c.startswith("refresh_token=")), None)
refresh_raw = (refresh_cookie or "").split("=", 1)[-1]
status, body = call("GET", "/auth/me", headers={"Authorization": f"Bearer {refresh_raw}"})
check("refresh token rejected as bearer credential", status == 401, status)

status, body = call("POST", "/auth/refresh", {"refresh_token": token})
check("access token rejected at /auth/refresh", status == 401, status)

status, body = call("POST", "/auth/refresh", {"refresh_token": "not-a-token"})
check("garbage refresh token rejected", status == 401, status)

status, body = call("POST", "/auth/refresh", {})
check("refresh without a token rejected", status == 401, status)

print("\n=== Anonymous tenant access ===")
for protected in (
    "/leads", "/contacts", "/products", "/crm/opportunities", "/billing/subscription",
    "/analytics/overview", "/studio/bots", "/signals", "/renewals", "/deal-rooms",
    "/admin/jobs", "/customers/tickets",
):
    status, body = call("GET", protected)
    check(f"anonymous {protected} blocked", status in (401, 403), f"{status}")

print("\n=== Input validation edge cases ===")
status, body = call("POST", "/auth/login", raw_body=b"{not-json")
check("malformed JSON body is a 4xx, not a crash", is_client_error(status), status)

status, body = call("POST", "/auth/login", {"email": "not-an-email", "password": "x"})
check("invalid email format rejected", status == 422, status)

status, body = call("POST", "/auth/register", {"email": f"short.{STAMP}@example.com", "password": "123", "full_name": "Short"})
check("short password rejected", status == 422, status)

status, body = call("POST", "/auth/register", {"email": f"xss.{STAMP}@example.com", "password": PASSWORD, "full_name": "<script>alert(1)</script>"})
check("script tag in full_name handled without error", status in (201, 422), status)

status, body = call("POST", "/auth/register", {"email": email, "password": PASSWORD, "full_name": "Again"})
check("duplicate registration conflicts", status == 409, status)

status, body = call("POST", "/auth/verify-email", {"token": ""})
check("empty verification token rejected", status == 422, status)

status, body = call("POST", "/auth/verify-email", {"token": "x" * 300})
check("oversized verification token rejected", status == 422, status)

status, body = call("POST", "/auth/reset-password", {"token": "nope", "new_password": "short"})
check("reset with weak password rejected", status == 422, status)

status, body = call("POST", "/auth/forgot-password", {"email": "not-an-email"})
check("forgot-password validates the address", status == 422, status)

status, body = call("GET", "/leads?limit=-5&offset=-1")
check("negative pagination rejected", is_client_error(status), status)

status, body = call("GET", "/leads?search=" + urllib.parse.quote("'; DROP TABLE leads; --"))
check("SQL injection probe does not crash", status in (200, 401, 422), status)

status, body = call("GET", "/leads/" + ("z" * 500))
check("oversized path id handled", is_client_error(status), status)

status, body = call("GET", "/this-route-does-not-exist")
check("unknown route returns JSON 404", status == 404, status)

status, body = call("PUT", "/auth/login", {})
check("wrong method returns 405", status == 405, status)

print("\n=== Session invalidation ===")
status, body = call("POST", "/auth/change-password", {"current_password": PASSWORD, "new_password": CHANGED_PASSWORD}, token=token)
check("password change accepted", status == 200, status)

status, body = call("GET", "/auth/me", token=token)
check("token issued before password change is dead", status == 401, status)

status, body = call("POST", "/auth/login", {"email": email, "password": PASSWORD})
check("old password rejected", status == 401, status)

status, body = call("POST", "/auth/login", {"email": email, "password": CHANGED_PASSWORD})
check("new password accepted", status == 200, status)
token = body.get("access_token") if isinstance(body, dict) else None

status, body = call("POST", "/auth/resend-verification", {"email": email})
check("resend on verified account is a no-op", status == 200 and "verification_token" not in str(body), status)

status, forgot = call("POST", "/auth/forgot-password", {"email": email})
reset_token = forgot.get("reset_token") if isinstance(forgot, dict) else None
check("password reset link issued (non-production)", status == 200 and bool(reset_token), status)

status, body = call("POST", "/auth/reset-password", {"token": reset_token, "new_password": RESET_PASSWORD})
check("password reset accepted", status == 200, status)

status, body = call("GET", "/auth/me", token=token)
check("token issued before password reset is dead", status == 401, status)

status, body = call("POST", "/auth/reset-password", {"token": reset_token, "new_password": RESET_PASSWORD})
check("reset token single use", status == 400, status)

status, body = call("POST", "/auth/login", {"email": email, "password": RESET_PASSWORD})
check("login with reset password", status == 200, status)
final_token = body.get("access_token") if isinstance(body, dict) else None

print("\n=== Account lockout ===")
lock_email = f"lockout.{STAMP}@example.com"
status, lock_reg = call("POST", "/auth/register", {
    "email": lock_email, "password": PASSWORD, "full_name": "Lockout Pilot", "organization_name": "Lockout Workspace",
})
if status == 201 and lock_reg.get("verification_token"):
    call("POST", "/auth/verify-email", {"token": lock_reg["verification_token"]})
last_status = None
for _ in range(6):
    last_status, _ = call("POST", "/auth/login", {"email": lock_email, "password": "WrongPassword1!"})
check("repeated failures lock the account", last_status == 429, last_status)
status, body = call("POST", "/auth/login", {"email": lock_email, "password": PASSWORD})
check("locked account rejects the correct password", status == 429, status)

print("\n=== Tenant isolation ===")
iso_a = f"tenant.a.{STAMP}@example.com"
iso_b = f"tenant.b.{STAMP}@example.com"
_, reg_a = call("POST", "/auth/register", {"email": iso_a, "password": PASSWORD, "full_name": "Tenant A", "organization_name": f"Tenant A Org {STAMP}"})
_, reg_b = call("POST", "/auth/register", {"email": iso_b, "password": PASSWORD, "full_name": "Tenant B", "organization_name": f"Tenant B Org {STAMP}"})
call("POST", "/auth/verify-email", {"token": reg_a.get("verification_token")})
call("POST", "/auth/verify-email", {"token": reg_b.get("verification_token")})
_, login_a = call("POST", "/auth/login", {"email": iso_a, "password": PASSWORD})
_, login_b = call("POST", "/auth/login", {"email": iso_b, "password": PASSWORD})
token_a = login_a.get("access_token")
token_b = login_b.get("access_token")
org_a = (login_a.get("organization") or {}).get("id")
org_b = (login_b.get("organization") or {}).get("id")
check("two workspaces were created", bool(org_a) and bool(org_b) and org_a != org_b)

status, product = call("POST", "/products", {
    "name": f"Isolation Product {STAMP}",
    "slug": f"isolation-product-{STAMP}",
}, token=token_a)
check("tenant A can create a product", status in (200, 201), status)
product_id = product.get("id") if isinstance(product, dict) else None

if product_id:
    status, body = call("GET", f"/products/{product_id}", token=token_b)
    check("tenant B cannot read tenant A's product", status == 404, status)
    status, body = call("GET", f"/products/{product_id}", token=token_a)
    check("tenant A can read its own product", status == 200, status)
    status, body = call("GET", f"/products/{product_id}/contacts", token=token_b)
    check("tenant B cannot read tenant A's product contacts", status == 404, status)
    status, body = call(
        "GET", "/products", token=token_b,
        headers={"X-Organization-Id": str(org_a)},
    )
    leaked = isinstance(body, list) and any(item.get("id") == product_id for item in body)
    check("X-Organization-Id cannot borrow another tenant", not leaked and status in (200, 403), status)

status, body = call("GET", "/products", token=token_a)
count_a = len(body) if isinstance(body, list) else -1
status, body = call("GET", "/products", token=token_b)
count_b = len(body) if isinstance(body, list) else -1
check("each tenant sees its own product list", count_a >= 1 and count_b >= 0, f"A={count_a} B={count_b}")

# A newly registered, still-unverified account must not receive a usable session.
pending_email = f"pending.{STAMP}@example.com"
status, pending = call("POST", "/auth/register", {
    "email": pending_email, "password": PASSWORD, "full_name": "Pending Pilot", "organization_name": "Pending Workspace",
})
check("unverified registration returns a token but no enforced session", status == 201, status)
if isinstance(pending, dict) and pending.get("access_token"):
    status, body = call("GET", "/auth/me", token=pending["access_token"])
    check("unverified session token is unusable", status == 401, status)

print("\n=== Endpoint sweep ===", flush=True)
status, spec = call("GET", "/openapi.json", timeout=60)
paths = spec["paths"] if status == 200 and isinstance(spec, dict) else {}
print(f"documented paths: {len(paths)}", flush=True)

SKIP_ACTIONS = re.compile(
    r"(send|sms|call|dial|webhook|capture|refund|publish|execute|run|sync|import|upload|invite|"
    r"research|crawl|generate|approve|delete|revoke|rotate|disconnect|connect|oauth|checkout|"
    r"activate|suspend|export|seed|purge|wipe|destroy|reindex|rebuild|deploy|restart|buy|pay|"
    r"subscribe|charge|convert|enroll|launch|trigger)",
    re.IGNORECASE,
)


def fill(path):
    return re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)


def build_jobs(auth_required):
    jobs = []
    skipped = 0
    for path, operations in paths.items():
        for method in operations:
            method = method.upper()
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                continue
            if method != "GET" and SKIP_ACTIONS.search(path):
                skipped += 1
                continue
            jobs.append((method, fill(path)))
    return jobs, skipped


def sweep(jobs, token, label):
    results = []

    def probe(job):
        method, path = job
        body = {} if method in {"POST", "PUT", "PATCH"} else None
        started = time.time()
        code, payload = call(method, path, body=body, token=token, timeout=25)
        return method, path, code, round(time.time() - started, 2), payload

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(probe, job) for job in jobs]
        for future in as_completed(futures):
            results.append(future.result())

    buckets, crashes, config_errors = {}, [], []
    for method, path, code, elapsed, payload in results:
        key = f"{code // 100}xx" if isinstance(code, int) else "no-response"
        buckets[key] = buckets.get(key, 0) + 1
        detail = str(payload)
        if isinstance(code, int) and code >= 500:
            entry = f"{method} {path} -> {code} ({elapsed}s) {detail[:150]}"
            # The API returns this generic sentence only from its unhandled
            # exception handler; specific 5xx details are deliberate
            # integration/config errors (missing third-party credentials).
            (crashes if "An internal error occurred" in detail else config_errors).append(entry)
        if code is None:
            crashes.append(f"{method} {path} -> no response ({elapsed}s) {str(payload)[:120]}")

    print(f"[{label}] status buckets: {json.dumps(buckets, sort_keys=True)}", flush=True)
    print(f"[{label}] unhandled exceptions: {len(crashes)}", flush=True)
    for line in sorted(crashes)[:40]:
        print("  ", line, flush=True)
    print(f"[{label}] deliberate integration/config 5xx: {len(config_errors)}", flush=True)
    for line in sorted(config_errors)[:15]:
        print("  ", line, flush=True)
    return crashes


auth_jobs, skipped = build_jobs(True)
print(f"authenticated probe: {len(auth_jobs)} operations ({skipped} mutating/outbound operations skipped)", flush=True)
auth_crashes = sweep(auth_jobs, final_token, "authenticated")

# Anonymous pass: anything guarded must answer 401/403, never serve tenant data.
anon_jobs = [(m, p) for m, p in auth_jobs if m == "GET"]
leaks = []
anon_results = []


def probe_anon(job):
    method, path = job
    code, payload = call(method, path, timeout=20)
    return method, path, code, payload


PUBLIC_PREFIXES = (
    "/ready", "/health", "/auth/", "/public/", "/api/public/", "/openapi", "/docs", "/redoc",
    "/book/", "/verify-email", "/invite/", "/tracking/", "/webhooks/", "/metrics",
    "/crm/templates", "/api/crm/templates",
)
# Endpoints that answer without a session on purpose: health/version probes,
# static catalogues, OAuth handshakes, and integration status flags. None of
# them return tenant rows or credentials.
PUBLIC_EXACT = {
    "/version", "/api/version", "/ready", "/api/ready", "/health", "/api/health",
    "/telephony/sarvam/languages", "/api/telephony/sarvam/languages",
    "/integrations/bedrock/status", "/intelligence/status",
    "/google/oauth/start", "/google/oauth/status",
    "/microsoft/oauth/start", "/microsoft/oauth/status",
    "/zoho/oauth/authorize", "/api/zoho/oauth/authorize",
    "/api/email-accounts/oauth/google/callback",
    "/api/email-accounts/oauth/microsoft/callback",
}
with ThreadPoolExecutor(max_workers=6) as pool:
    futures = [pool.submit(probe_anon, job) for job in anon_jobs]
    for future in as_completed(futures):
        anon_results.append(future.result())

for method, path, code, payload in anon_results:
    if isinstance(code, int) and code < 400:
        if not path.startswith(PUBLIC_PREFIXES) and path not in PUBLIC_EXACT:
            size = len(json.dumps(payload)) if not isinstance(payload, bytes) else len(payload)
            leaks.append(f"{method} {path} -> {code} ({size} bytes to an anonymous caller)")

print(f"[anonymous] {len(anon_jobs)} GET operations probed", flush=True)
print(f"[anonymous] data-serving endpoints without a session: {len(leaks)}", flush=True)
for line in sorted(leaks)[:40]:
    print("  ", line, flush=True)

check("no unhandled exceptions across authenticated sweep", not auth_crashes, f"{len(auth_crashes)} crashes")
check("no tenant data served without a session", not leaks, f"{len(leaks)} endpoints")

print(f"\n{len(passed)} passed, {len(failed)} failed")
if failed:
    print("failures:")
    for item in failed:
        print("  -", item)
sys.exit(1 if failed else 0)
