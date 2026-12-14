"""Tests for the Asterisk runtime: provisioning, dialplan, AMI, recordings."""
import os
import struct
import wave
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.database import Base
import app.main  # noqa: F401  (registers every model for create_all)
from app.telephony import asterisk_provisioner as prov
from app.telephony import ami
from app.telephony.models import (
    CallRecord, TelephonyExtension, TelephonySipTrunk,
)
from app.telephony.recording_pipeline import (
    _org_recording_path, _looks_like_wav, recording_file_for_call,
    recordings_root,
)


@pytest.fixture
def rt_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'rt.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        org = Organization(id="org-rt", name="RT", slug="rt", plan="pro")
        user = User(id="user-rt-1", email="a@rt.com",
                    hashed_password="x", full_name="Agent")
        s.add_all([org, user,
                   OrganizationMember(organization_id=org.id,
                                      user_id=user.id, role="admin",
                                      status="active")])
        s.commit()
    return factory


def _trunk(**kw):
    base = dict(id="trunk-12345678-abcd", organization_id="org-rt",
                name="Main SIP", host="sip.example.com", port=5060,
                transport="udp", auth_type="register",
                username="pbx_user", caller_ids=["+15550001111"],
                allowed_prefixes=[], max_channels=4, is_active=True)
    base.update(kw)
    return TelephonySipTrunk(**base)


# ------------------------------------------------------------ conf safety --

def test_trunk_sections_valid():
    conf = prov.trunk_sections(_trunk(), "s3cret")
    assert "[trunk_ep_trunk-12]" in conf
    assert "type=endpoint" in conf
    assert "transport=transport-udp" in conf
    assert "context=from-pstn" in conf
    assert "type=registration" in conf
    assert "password=s3cret" in conf
    assert "max_channels=4" in conf


def test_trunk_host_injection_rejected():
    with pytest.raises(ValueError):
        prov.trunk_sections(_trunk(host="evil.com\n[general]\ntype=global"), "x")
    with pytest.raises(ValueError):
        prov.trunk_sections(_trunk(host="bad host!"), "x")
    with pytest.raises(ValueError):
        prov.trunk_sections(_trunk(transport="bogus"), "x")


def test_register_auth_requires_password():
    with pytest.raises(ValueError):
        prov.trunk_sections(_trunk(), None)
    # ip-auth trunks need no password
    conf = prov.trunk_sections(_trunk(auth_type="ip"), None)
    assert "type=registration" not in conf


def test_agent_sections():
    ext = TelephonyExtension(
        id="e1", organization_id="org-rt", user_id="user-rt-1",
        extension="1001", sip_username="u_orgrt_ab12",
        password_encrypted=b"x", display_name='Agent "A"')
    conf = prov.agent_sections(ext, "pw")
    assert "[1001]" in conf
    assert "transport=transport-wss" in conf
    assert "webrtc=yes" in conf
    assert "username=u_orgrt_ab12" in conf
    assert '"Agent A"' in conf  # quotes stripped


def test_dialplan_contexts():
    trunk = _trunk()
    trunk.sync_status = "active"
    out = prov.outbound_dialplan([trunk])
    assert "[outbound-pstn]" in out and "trunk_ep_trunk-12" in out
    inc = prov.inbound_dialplan([])
    assert "[inbound-route]" in inc and "PJSIP/1001" in inc
    cc = prov.click2call_dialplan([trunk])
    assert "[click2call]" in cc and "CALLERID(num)=${FROM_NUMBER}" in cc
    td = prov.transfer_dialplan()
    assert "[transfer-dial]" in td and "_XXXX" in td
    # no active trunk → safe failure, not silent routing
    dead = prov.click2call_dialplan([_trunk(sync_status="pending")])
    assert "trunk_ep_" not in dead


# ------------------------------------------------------- provision + sync --

def test_provision_extension_allocates_and_syncs(rt_db, monkeypatch, tmp_path):
    monkeypatch.setenv("ASTERISK_DYNAMIC_DIR", str(tmp_path))
    monkeypatch.setattr(prov, "engine_endpoints",
                        lambda: {"1000", "1001"})
    reloaded = []
    monkeypatch.setattr(prov, "reload_engine", lambda: reloaded.append(1))
    with rt_db() as s:
        ext = prov.provision_extension(s, "org-rt", "user-rt-1", "Agent")
        assert ext.extension == "1000"
        assert ext.sync_status == "active"
        assert ext.sip_username.startswith("u_")
        # idempotent: same user → same extension
        ext2 = prov.provision_extension(s, "org-rt", "user-rt-1")
        assert ext2.id == ext.id
        # second user gets next extension
        from app.auth.models import User as U
        s.add(U(id="user-rt-2", email="b@rt.com", hashed_password="x",
                full_name="B"))
        s.commit()
        ext3 = prov.provision_extension(s, "org-rt", "user-rt-2")
        assert ext3.extension == "1001"
    # conf files were written
    assert (tmp_path / "pjsip_dynamic.conf").exists()
    assert (tmp_path / "extensions_custom.conf").exists()
    pjsip = (tmp_path / "pjsip_dynamic.conf").read_text()
    assert "[1000]" in pjsip and "webrtc=yes" in pjsip


def test_trunk_sync_verifies_engine(rt_db, monkeypatch, tmp_path):
    monkeypatch.setenv("ASTERISK_DYNAMIC_DIR", str(tmp_path))
    monkeypatch.setattr(prov, "reload_engine", lambda: None)
    with rt_db() as s:
        trunk = _trunk()
        s.add(trunk)
        s.commit()
        # endpoint missing → failed
        monkeypatch.setattr(prov, "engine_endpoints", lambda: set())
        prov.sync_trunk(s, trunk)
        assert trunk.sync_status == "failed"
        assert trunk.sync_error
        # endpoint present → active
        monkeypatch.setattr(prov, "engine_endpoints",
                            lambda: {"trunk_ep_trunk-12"})
        prov.sync_trunk(s, trunk)
        assert trunk.sync_status == "active"
        assert trunk.last_sync_at is not None
        # drift detection flips a stale "active" trunk
        monkeypatch.setattr(prov, "engine_endpoints", lambda: set())
        stats = prov.reconcile(s)
        assert stats["drifted"] == 1
        assert trunk.sync_status == "failed"
        assert "drift" in trunk.sync_error


# ------------------------------------------------------------------- AMI ---

def test_ami_pack_and_blind_transfer(monkeypatch):
    assert ami._pack({"Action": "Redirect", "Channel": "PJSIP/1001-0001",
                      "Exten": "1002"}).endswith(b"\r\n\r\n")
    seen = {}

    def fake_command(fields):
        seen.update(fields)
        return {"Response": "Success"}
    monkeypatch.setattr(ami, "command", fake_command)
    ami.blind_transfer("PJSIP/1001-0001", "1002")
    assert seen["Action"] == "Redirect"
    assert seen["Context"] == "transfer-dial"
    assert seen["Exten"] == "1002"


# ------------------------------------------------------------- recordings --

def _make_wav(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000)  # 1s of silence


def test_recording_store_and_playback(rt_db, monkeypatch, tmp_path):
    mon = tmp_path / "monitor"
    rec = tmp_path / "recordings"
    monkeypatch.setenv("ASTERISK_MONITOR_DIR", str(mon))
    monkeypatch.setenv("RECORDINGS_DIR", str(rec))
    _make_wav(mon / "chan-abc.wav")
    with rt_db() as s:
        call = CallRecord(
            id="call-1", organization_id="org-rt",
            direction="outbound", from_number="+15550001111",
            to_number="+15551234567", status="completed",
            provider="asterisk", provider_call_id="chan-abc")
        s.add(call)
        s.commit()
        from app.telephony.recording_pipeline import store_asterisk_recording
        assert store_asterisk_recording(s, call) is True
        assert call.recording_status == "stored"
        assert call.recording_path.endswith("call-1.wav")
        # stored under tenant dir
        assert str(rec / "org-rt" / "call-1.wav") == call.recording_path
        # playback resolution enforces tenant path
        f = recording_file_for_call(call)
        assert f is not None and f.exists()
        # a path outside the org dir is rejected
        call.recording_path = "/etc/passwd"
        assert recording_file_for_call(call) is None


def test_recording_validation_rejects_bad_files(rt_db, monkeypatch, tmp_path):
    mon = tmp_path / "monitor"
    monkeypatch.setenv("ASTERISK_MONITOR_DIR", str(mon))
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "rec"))
    mon.mkdir(parents=True, exist_ok=True)
    (mon / "chan-bad.wav").write_bytes(b"NOTAWAVEFILE" + b"\x00" * 500)
    with rt_db() as s:
        call = CallRecord(
            id="call-2", organization_id="org-rt", direction="outbound",
            from_number="+1", to_number="+2", status="completed",
            provider="asterisk", provider_call_id="chan-bad")
        s.add(call)
        s.commit()
        from app.telephony.recording_pipeline import store_asterisk_recording
        assert store_asterisk_recording(s, call) is False
        # missing file → False, status untouched
        call2 = CallRecord(
            id="call-3", organization_id="org-rt", direction="outbound",
            from_number="+1", to_number="+2", status="completed",
            provider="asterisk", provider_call_id="chan-none")
        s.add(call2)
        s.commit()
        assert store_asterisk_recording(s, call2) is False


def test_wav_magic_check(tmp_path):
    p = tmp_path / "x.wav"
    _make_wav(p)
    assert _looks_like_wav(p)
    p.write_bytes(b"garbage")
    assert not _looks_like_wav(p)
