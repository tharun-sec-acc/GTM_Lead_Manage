"""Exercise a disposable local stack through the production Next.js proxy."""

from io import BytesIO
import os
import secrets
import time
from uuid import uuid4

import httpx
from openpyxl import Workbook


BASE_URL = os.environ.get("SMOKE_BASE_URL", "http://127.0.0.1:38101")


def request(client: httpx.Client, method: str, path: str, expected: int = 200, **kwargs):
    response = client.request(method, path, **kwargs)
    if response.status_code != expected:
        raise AssertionError(f"{method} {path} returned {response.status_code}, expected {expected}")
    return response.json()


def wait_for(client: httpx.Client, path: str, ready, timeout: int = 60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = client.get(path)
            if response.is_success and ready(response.json()):
                return response.json()
        except httpx.TransportError:
            pass
        time.sleep(1)
    raise TimeoutError(f"{path} did not become ready")


def run():
    with httpx.Client(base_url=BASE_URL, timeout=10) as client:
        wait_for(client, "/ready", lambda obj: obj["status"] == "ready")
        request(client, "GET", "/leads", 401)
        run_id = uuid4().hex[:10]
        email = f"smoke-{run_id}@example.com"
        password = "Smoke-" + secrets.token_urlsafe(24)
        registration = request(client, "POST", "/auth/register", 201, json={
            "email": email,
            "password": password,
            "full_name": "Smoke Operator",
            "organization_name": f"Smoke Workspace {run_id}",
        })
        login = client.post("/auth/login", json={"email": email, "password": password})
        if login.status_code == 403 and registration.get("verification_token"):
            verify = client.post("/auth/verify-email", json={"token": registration["verification_token"]})
            if verify.status_code != 200:
                raise AssertionError(f"POST /auth/verify-email returned {verify.status_code}, expected 200")
            login = client.post("/auth/login", json={"email": email, "password": password})
        if login.status_code != 200:
            raise AssertionError(f"POST /auth/login returned {login.status_code}, expected 200")
        assert request(client, "GET", "/auth/me")["email"] == email

        workbook = Workbook()
        workbook.active.append(["Company", "Domain"])
        workbook.active.append([f"Smoke Company {run_id}", "demo.example.com"])
        with BytesIO() as contents:
            workbook.save(contents)
            batch = request(client, "POST", "/batches", 201, files={
                "file": ("smoke.xlsx", contents.getvalue(),
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            })
        batch_path = f"/batches/{batch['id']}"
        request(client, "POST", f"{batch_path}/start", json={"mapping": {
            "company_name": "Company", "domain": "Domain",
        }})
        wait_for(client, batch_path, lambda obj: obj["status"] == "completed")
        leads = request(client, "GET", "/leads", params={"search": run_id})
        assert len(leads) == 1 and leads[0]["domain"] == "demo.example.com"

        campaign = request(client, "POST", "/campaigns", 201,
                           json={"name": "Outreach smoke test", "mode": "manual", "delays": []})
        campaign_path = f"/campaigns/{campaign['id']}"
        request(client, "POST", f"{campaign_path}/enrollments", 201,
                json={"lead_id": leads[0]["id"], "recipient": "recipient@example.com"})
        detail = request(client, "GET", campaign_path)
        message = detail["enrollments"][0]["messages"][0]
        approved = request(client, "POST", f"/messages/{message['id']}/approve",
                           json={"subject": message["subject"], "body": message["body"]})
        assert approved["status"] == "approved" and approved["sent_at"] is None
    print("Stack smoke passed: sign-in, worker import, lead search, and outreach approval")


if __name__ == "__main__":
    run()
