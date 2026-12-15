"""Tests for authenticated provider recording retrieval, SSRF guards and retention."""
import base64
import hashlib
import io
import wave
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.telephony import recording_retrieval as rr
from app.telephony.models import CallRecord


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 4000)
    return buf.getvalue()


@pytest.fixture
def rec_db(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "recordings"))
    monkeypatch.setattr(rr, "_resolve_host_ips", lambda host: {"93.184.216.34"})
    engine = create_engine(f"sqlite:///{tmp_path / 'rec.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as s:
        org = Organization(id="org-rec-a", name="Rec A", slug="rec-a", plan="pro")
        org_b = Organization(id="org-rec-b", name="Rec B", slug="rec-b", plan="pro")
        user = User(id="user-rec-1", email="rec@a.com",
                    hashed_password=hash_password("x"), full_name="Rec")
        s.add_all([
            org, org_b, user,
            OrganizationMember(organization_id=org.id, user_id=user.id,
                               role="admin", status="active"),
            OrganizationMember(organization_id=org_b.id, user_id=user.id,
                               role="admin", status="active"),
        ])
        s.commit()
    yield factory, tmp_path
    app.dependency_overrides.pop(get_db, None)


def _headers(org_id="org-rec-a"):
    token, _, _ = create_access_token("user-rec-1", org_id, "admin")
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def _add_call(factory, **overrides):
    base = dict(
        id="call-rec-1", organization_id="org-rec-a", direction="outbound",
        from_number="+15550001111", to_number="+15551234567",
        status="completed", provider="twilio",
        provider_call_id="CA123",
        recording_status="none",
        recording_url="https://api.twilio.com/2010-04-01/Accounts/AC123/Recordings/RE1.json",
    )
    base.update(overrides)
    with factory() as s:
        call = CallRecord(**base)
        s.add(call)
        s.commit()
        return call.id


class _FakeStreamResponse:
    def __init__(self, status=200, chunks=None):
        self.status_code = status
        self._chunks = chunks or []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_bytes(self, size=65536):
        for c in self._chunks:
            yield c


def _install_http(monkeypatch, *, status=200, chunks=None):
    calls = []

    class FakeClient:
        def __init__(self, *a, **kw):
            self.kwargs = kw

        def close(self):
            pass

        def stream(self, method, url, headers=None):
            calls.append({"method": method, "url": url, "headers": headers or {}})
            return _FakeStreamResponse(status, chunks)

    monkeypatch.setattr(rr.httpx, "Client", FakeClient)
    return calls


def _install_creds(monkeypatch, creds):
    monkeypatch.setattr(
        "app.tenant_integrations.service.get_tenant_credential",
        lambda db, org_id, provider: creds,
    )


# ------------------------------------------------------------- SSRF --------

def test_validate_recording_url_rejects_ssrf_and_bad_hosts(monkeypatch):
    monkeypatch.setattr(rr, "_resolve_host_ips", lambda host: {"93.184.216.34"})
    assert rr.validate_recording_url(
        "https://api.twilio.com/2010-04-01/Accounts/AC1/Recordings/RE1.json", "twilio"
    ).startswith("https://api.twilio.com/")

    for url in (
        "http://api.twilio.com/x",
        "https://evil.example.com/x",
        "https://api.twilio.com.evil.example/x",
        "https://user:pass@api.twilio.com/x",
        "https://api.twilio.com:8443/x",
        "https://127.0.0.1/x",
    ):
        with pytest.raises(rr.RecordingRetrievalError):
            rr.validate_recording_url(url, "twilio")

    monkeypatch.setattr(rr, "_resolve_host_ips", lambda host: {"10.0.0.5"})
    with pytest.raises(rr.RecordingRetrievalError) as exc:
        rr.validate_recording_url("https://api.twilio.com/x", "twilio")
    assert exc.value.code == "private_destination"

    monkeypatch.setattr(rr, "_resolve_host_ips", lambda host: {"93.184.216.34"})
    assert rr.validate_recording_url("https://api.vonage.com/files/a", "vonage")
    assert rr.validate_recording_url("https://api.telnyx.com/v2/recordings/a", "telnyx")


# ------------------------------------------------------ happy path ---------

def test_twilio_recording_retrieval_stores_file_and_checksum(rec_db, monkeypatch):
    factory, tmp_path = rec_db
    call_id = _add_call(factory)
    wav = _wav_bytes()
    _install_creds(monkeypatch, {"account_sid": "AC123", "auth_token": "tok-secret"})
    calls = _install_http(monkeypatch, chunks=[wav[:500], wav[500:]])
    monkeypatch.setattr(
        "app.telephony.recording_pipeline.queue_recording_pipeline.delay",
        lambda call_id: None,
    )
    client = TestClient(app)

    res = client.post(f"/telephony/calls/{call_id}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["recording_status"] == "stored"
    assert body["checksum_sha256"] == hashlib.sha256(wav).hexdigest()
    assert body["already_stored"] is False

    # Provider received Basic auth and the media .wav URL, not the JSON URL.
    assert len(calls) == 1
    assert calls[0]["url"].endswith("/Accounts/AC123/Recordings/RE1.wav")
    expected = "Basic " + base64.b64encode(b"AC123:tok-secret").decode()
    assert calls[0]["headers"]["Authorization"] == expected

    # File stored under the tenant directory.
    stored = tmp_path / "recordings" / "org-rec-a" / f"{call_id}.wav"
    assert stored.exists()
    assert stored.read_bytes() == wav

    with factory() as s:
        call = s.get(CallRecord, call_id)
        assert call.recording_path == str(stored)
        assert call.recording_url == f"/telephony/calls/{call_id}/recording/file"
        assert call.recording_original_url.startswith("https://api.twilio.com/")
        assert call.recording_retrieved_at is not None

    # Authorized playback streams the stored audio.
    play = client.get(f"/telephony/calls/{call_id}/recording/file", headers=_headers())
    assert play.status_code == 200
    assert play.headers["content-type"].startswith("audio/wav")
    assert play.content == wav

    # Second retrieval is idempotent and does not download again.
    again = client.post(f"/telephony/calls/{call_id}/recording/retrieve",
                        headers=_headers())
    assert again.status_code == 200
    assert again.json()["already_stored"] is True
    assert len(calls) == 1

    # Another organization cannot retrieve or play this call.
    assert client.post(
        f"/telephony/calls/{call_id}/recording/retrieve",
        headers=_headers("org-rec-b"),
    ).status_code == 404
    assert client.get(
        f"/telephony/calls/{call_id}/recording/file",
        headers=_headers("org-rec-b"),
    ).status_code == 404


def test_vonage_and_telnyx_use_their_auth(rec_db, monkeypatch):
    factory, _ = rec_db
    call_id = _add_call(
        factory, id="call-rec-2", provider="vonage", provider_call_id="v1",
        recording_url="https://api.nexmo.com/v1/files/file-123",
    )
    _install_creds(monkeypatch, {"api_key": "vk", "api_secret": "vs"})
    calls = _install_http(monkeypatch, chunks=[_wav_bytes()])
    monkeypatch.setattr(
        "app.telephony.recording_pipeline.queue_recording_pipeline.delay",
        lambda call_id: None,
    )
    client = TestClient(app)
    res = client.post(f"/telephony/calls/{call_id}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 200, res.text
    assert calls[-1]["headers"]["Authorization"] == "Basic " + base64.b64encode(b"vk:vs").decode()

    call_id2 = _add_call(
        factory, id="call-rec-3", provider="telnyx", provider_call_id="t1",
        recording_url="https://api.telnyx.com/v2/recordings/rec-1/download",
    )
    _install_creds(monkeypatch, {"api_key": "tk-secret"})
    calls2 = _install_http(monkeypatch, chunks=[_wav_bytes()])
    res = client.post(f"/telephony/calls/{call_id2}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 200, res.text
    assert calls2[-1]["headers"]["Authorization"] == "Bearer tk-secret"


# ------------------------------------------------------ failure paths ------

def test_retrieval_blocks_bad_media_redirects_and_ownership(rec_db, monkeypatch):
    factory, _ = rec_db
    monkeypatch.setattr(
        "app.telephony.recording_pipeline.queue_recording_pipeline.delay",
        lambda call_id: None,
    )
    _install_creds(monkeypatch, {"account_sid": "AC123", "auth_token": "tok"})
    client = TestClient(app)

    # HTML body is rejected.
    call_html = _add_call(factory, id="call-html")
    _install_http(monkeypatch, chunks=[b"<html><body>not audio</body></html>" * 10])
    res = client.post(f"/telephony/calls/{call_html}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "invalid_media"

    # Redirects are not followed.
    call_redirect = _add_call(factory, id="call-redirect")
    _install_http(monkeypatch, status=302, chunks=[])
    res = client.post(f"/telephony/calls/{call_redirect}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 502
    assert res.json()["detail"]["code"] == "redirect_blocked"

    # Recording URL account must match the connected Twilio account.
    call_other = _add_call(
        factory, id="call-other",
        recording_url="https://api.twilio.com/2010-04-01/Accounts/AC999/Recordings/RE2.json",
    )
    res = client.post(f"/telephony/calls/{call_other}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "ownership_check_failed"

    # Untrusted stored URL host is rejected before any HTTP call.
    call_evil = _add_call(
        factory, id="call-evil",
        recording_url="https://evil.example.com/recording.wav",
    )
    calls = _install_http(monkeypatch, chunks=[_wav_bytes()])
    res = client.post(f"/telephony/calls/{call_evil}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "host_not_allowed"
    assert calls == []

    # Missing provider credentials return a clear conflict.
    _install_creds(monkeypatch, {})
    call_nocreds = _add_call(factory, id="call-nocreds")
    res = client.post(f"/telephony/calls/{call_nocreds}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "provider_credentials_missing"

    # Oversized downloads are rejected.
    _install_creds(monkeypatch, {"account_sid": "AC123", "auth_token": "tok"})
    call_big = _add_call(factory, id="call-big")
    calls = _install_http(monkeypatch, chunks=[_wav_bytes(), b"\x00" * (rr.MAX_RECORDING_BYTES + 10)])
    res = client.post(f"/telephony/calls/{call_big}/recording/retrieve",
                      headers=_headers())
    assert res.status_code == 413
    assert res.json()["detail"]["code"] == "recording_too_large"


# ------------------------------------------------------ delete/retention ---

def test_recording_delete_purge(rec_db, monkeypatch):
    factory, tmp_path = rec_db
    _install_creds(monkeypatch, {"account_sid": "AC123", "auth_token": "tok"})
    _install_http(monkeypatch, chunks=[_wav_bytes()])
    monkeypatch.setattr(
        "app.telephony.recording_pipeline.queue_recording_pipeline.delay",
        lambda call_id: None,
    )
    client = TestClient(app)

    call_id = _add_call(factory, id="call-del")
    assert client.post(f"/telephony/calls/{call_id}/recording/retrieve",
                       headers=_headers()).status_code == 200
    stored = tmp_path / "recordings" / "org-rec-a" / f"{call_id}.wav"
    assert stored.exists()

    deleted = client.delete(f"/telephony/calls/{call_id}/recording", headers=_headers())
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] is True
    assert not stored.exists()
    with factory() as s:
        call = s.get(CallRecord, call_id)
        assert call.recording_status == "deleted"
        assert call.recording_path is None
        assert call.recording_deleted_at is not None

    # Purge removes recordings older than the retention window.
    call_old = _add_call(factory, id="call-old")
    assert client.post(f"/telephony/calls/{call_old}/recording/retrieve",
                       headers=_headers()).status_code == 200
    with factory() as s:
        call = s.get(CallRecord, call_old)
        call.ended_at = datetime.now(timezone.utc) - timedelta(days=45)
        s.commit()
    old_file = tmp_path / "recordings" / "org-rec-a" / f"{call_old}.wav"
    assert old_file.exists()
    purge = client.post("/telephony/recordings/purge?older_than_days=30",
                        headers=_headers())
    assert purge.status_code == 200, purge.text
    assert purge.json()["purged"] == 1
    assert not old_file.exists()
