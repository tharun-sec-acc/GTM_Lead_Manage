"""Inbound Messenger and Instagram webhook tests."""
import hashlib
import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization
from app.config import settings
from app.conversations.models import Conversation, ConversationAccount, ConversationMessage
from app.conversations.service import ingest_inbound
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def meta_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_secret", "test-meta-secret")
    monkeypatch.setattr(settings, "meta_webhook_verify_token", "test-verify-token")
    engine = create_engine(f"sqlite:///{tmp_path / 'meta.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as s:
        org_a = Organization(id="org-meta-a", name="Meta A", slug="meta-a", plan="pro")
        org_b = Organization(id="org-meta-b", name="Meta B", slug="meta-b", plan="pro")
        s.add_all([org_a, org_b])
        s.flush()
        s.add_all([
            ConversationAccount(
                organization_id="org-meta-a", channel="messenger", provider="meta",
                sender_id="PAGE_A", display_name="Page A", status="connected",
            ),
            ConversationAccount(
                organization_id="org-meta-a", channel="instagram", provider="meta",
                sender_id="IG_A", display_name="@a", status="connected",
            ),
            ConversationAccount(
                organization_id="org-meta-b", channel="messenger", provider="meta",
                sender_id="PAGE_B", display_name="Page B", status="connected",
            ),
        ])
        s.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _signed(payload: dict) -> tuple[bytes, dict]:
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"test-meta-secret", raw, hashlib.sha256).hexdigest()
    return raw, {"Content-Type": "application/json", "X-Hub-Signature-256": sig}


def _message_event(object_type="page", entry_id="PAGE_A", sender="PSID_1",
                   mid="m_1", text="Hello from Messenger"):
    return {
        "object": object_type,
        "entry": [{
            "id": entry_id,
            "messaging": [{
                "sender": {"id": sender},
                "recipient": {"id": entry_id},
                "timestamp": int(time.time() * 1000),
                "message": {"mid": mid, "text": text},
            }],
        }],
    }


def test_meta_webhook_challenge(meta_db):
    client = TestClient(app)
    ok = client.get("/public/webhooks/meta?hub.mode=subscribe&hub.verify_token=test-verify-token&hub.challenge=98765")
    assert ok.status_code == 200
    assert ok.text == "98765"
    bad = client.get("/public/webhooks/meta?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=98765")
    assert bad.status_code == 403


def test_meta_webhook_rejects_bad_signature(meta_db):
    client = TestClient(app)
    raw, headers = _signed(_message_event())
    headers["X-Hub-Signature-256"] = "sha256=deadbeef"
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 401


def test_messenger_inbound_message_ingestion_and_idempotency(meta_db):
    client = TestClient(app)
    factory = meta_db
    payload = _message_event()
    raw, headers = _signed(payload)

    first = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["stored"] == 1

    duplicate = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["stored"] == 0

    with factory() as s:
        conv = s.scalar(select(Conversation).where(
            Conversation.organization_id == "org-meta-a",
            Conversation.channel == "messenger",
            Conversation.external_thread_id == "PSID_1",
        ))
        assert conv is not None
        assert conv.unread_count == 1
        msgs = s.scalars(select(ConversationMessage).where(
            ConversationMessage.conversation_id == conv.id)).all()
        assert len(msgs) == 1
        assert msgs[0].direction == "inbound"
        assert msgs[0].body == "Hello from Messenger"
        assert msgs[0].external_id == "m_1"
        # Tenant B has nothing from this event.
        assert s.scalar(select(Conversation).where(
            Conversation.organization_id == "org-meta-b")) is None


def test_instagram_attachment_and_tenant_resolution(meta_db):
    client = TestClient(app)
    factory = meta_db
    payload = {
        "object": "instagram",
        "entry": [{
            "id": "IG_A",
            "messaging": [{
                "sender": {"id": "IGSID_9"},
                "recipient": {"id": "IG_A"},
                "timestamp": int(time.time() * 1000),
                "message": {
                    "mid": "ig_m_1",
                    "attachments": [{"type": "image", "payload": {"url": "https://cdn.example/img.jpg"}}],
                },
            }],
        }],
    }
    raw, headers = _signed(payload)
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 200, res.text

    with factory() as s:
        conv = s.scalar(select(Conversation).where(
            Conversation.organization_id == "org-meta-a",
            Conversation.channel == "instagram",
        ))
        assert conv is not None
        msg = s.scalar(select(ConversationMessage).where(
            ConversationMessage.conversation_id == conv.id))
        assert "image attachment" in msg.body
        assert msg.provider_payload["message"]["mid"] == "ig_m_1"

    # Event for an unknown account is ignored and never guesses a tenant.
    unknown = _message_event(entry_id="PAGE_UNKNOWN")
    raw, headers = _signed(unknown)
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 200
    assert res.json()["stored"] == 0

    # Echo messages are not ingested as inbound.
    echo = _message_event(mid="m_echo")
    echo["entry"][0]["messaging"][0]["message"]["is_echo"] = True
    raw, headers = _signed(echo)
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 200
    assert res.json()["stored"] == 0

    # Unsupported object type is ignored.
    other = _message_event()
    other["object"] = "user"
    raw, headers = _signed(other)
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 200
    assert res.json().get("stored", 0) == 0


def test_messenger_delivery_and_read_events(meta_db):
    client = TestClient(app)
    factory = meta_db
    with factory() as s:
        org = s.get(Organization, "org-meta-a")
        conv, msg, created = ingest_inbound(
            s, org, channel="messenger", sender_address="PSID_7",
            body="inbound first", external_id="in_7", external_thread_id="PSID_7",
        )
        assert created is True
        outbound = ConversationMessage(
            organization_id="org-meta-a", conversation_id=conv.id,
            direction="outbound", channel="messenger", body="Our reply",
            status="sent", external_id="out_7",
        )
        s.add(outbound)
        s.commit()
        conv_id = conv.id
    now_ms = int(time.time() * 1000) + 5000

    delivery = {
        "object": "page",
        "entry": [{
            "id": "PAGE_A",
            "messaging": [{
                "sender": {"id": "PSID_7"},
                "recipient": {"id": "PAGE_A"},
                "timestamp": now_ms,
                "delivery": {"mids": ["out_7"], "watermark": now_ms},
            }],
        }],
    }
    raw, headers = _signed(delivery)
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["updated"] == 1
    with factory() as s:
        msg = s.scalar(select(ConversationMessage).where(ConversationMessage.external_id == "out_7"))
        assert msg.status == "delivered"

    read = {
        "object": "page",
        "entry": [{
            "id": "PAGE_A",
            "messaging": [{
                "sender": {"id": "PSID_7"},
                "recipient": {"id": "PAGE_A"},
                "timestamp": now_ms + 1000,
                "read": {"watermark": now_ms + 1000},
            }],
        }],
    }
    raw, headers = _signed(read)
    res = client.post("/public/webhooks/meta", content=raw, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["updated"] == 1
    with factory() as s:
        msg = s.scalar(select(ConversationMessage).where(ConversationMessage.external_id == "out_7"))
        assert msg.status == "read"
        conv = s.get(Conversation, conv_id)
        assert conv.unread_count == 1
