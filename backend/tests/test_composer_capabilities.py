"""Composer backend: email threading/rich/reply-all/forward, WhatsApp interactive/media."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import OAuthConnection, Organization, OrganizationMember, User
from app.auth.security import create_access_token, encrypt_token
from app.config import settings
from app.conversations import service as conv_service
from app.conversations.models import (
    ChannelConsent,
    Conversation,
    ConversationMessage,
)
from app.database import Base, get_db
from app.main import app
from app.models import Lead


@pytest.fixture
def composer_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "conversation_send_enabled", True)
    engine = create_engine(f"sqlite:///{tmp_path / 'composer.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    now = datetime.now(timezone.utc)
    with factory() as s:
        org = Organization(id="org-cmp", name="Composer Org", slug="composer-org", plan="pro")
        s.add(org)
        s.flush()
        s.add_all([
            User(id="user-cmp", email="cmp@x.com", hashed_password="x", full_name="Agent"),
            OrganizationMember(organization_id="org-cmp", user_id="user-cmp", role="admin", status="active"),
        ])
        s.flush()
        s.add(Lead(id="lead-cmp", organization_id="org-cmp", company_name="Acme",
                   company_key="acme", email="buyer@acme.test", phone="+15550001234"))
        s.add(OAuthConnection(
            organization_id="org-cmp", user_id="user-cmp", provider="google",
            account_email="sales@org.test", status="connected",
            refresh_token_encrypted=encrypt_token("refresh"),
            access_token_encrypted=encrypt_token("access"),
        ))
        s.flush()
        conv_service.upsert_account(
            s, org, channel="whatsapp", provider="meta", sender_id="PHONE_CMP",
            display_name="Acme WhatsApp", credentials={"access_token": "tok"},
        )
        s.add_all([
            Conversation(id="conv-email", organization_id="org-cmp", channel="email",
                         lead_id="lead-cmp", subject="Pricing", status="open",
                         last_message_at=now, created_at=now, updated_at=now),
            Conversation(id="conv-wa", organization_id="org-cmp", channel="whatsapp",
                         lead_id="lead-cmp", subject="Chat", status="open",
                         last_message_at=now, created_at=now, updated_at=now),
        ])
        s.flush()
        s.add_all([
            ConversationMessage(
                organization_id="org-cmp", conversation_id="conv-email",
                direction="inbound", channel="email", body="Question",
                external_id="<inbound-1@acme.test>", status="received",
                created_at=now,
            ),
            ConversationMessage(
                organization_id="org-cmp", conversation_id="conv-wa",
                direction="inbound", channel="whatsapp", body="Hi",
                external_id="wa-in-1", status="received", created_at=now,
            ),
        ])
        s.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers():
    token, _, _ = create_access_token("user-cmp", "org-cmp", "admin")
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": "org-cmp"}


def test_capabilities_report_connected_whatsapp_and_accounts(composer_db):
    client = TestClient(app)
    res = client.get("/inbox/channels/capabilities", headers=_headers())
    assert res.status_code == 200, res.text
    channels = {c["channel"]: c for c in res.json()["channels"]}
    wa = channels["whatsapp"]
    assert wa["connected"] is True
    assert {"templates", "interactive_buttons", "media"}.issubset(set(wa["capabilities"]))
    assert wa["accounts"][0]["sender_id"] == "PHONE_CMP"
    assert wa["accounts"][0]["display_name"] == "Acme WhatsApp"
    assert channels["sms"]["connected"] is False


def test_email_threading_rich_body_reply_all_and_forward(composer_db, monkeypatch):
    captured = {}

    counter = {"n": 0}

    def fake_send_email(session, connection, **kwargs):
        captured.update(kwargs)
        counter["n"] += 1
        return {"message_id": f"<sent-{counter['n']}@org.test>", "thread_id": "thread-1"}

    monkeypatch.setattr(conv_service, "send_email_via_account", fake_send_email)
    client = TestClient(app)
    headers = _headers()

    # Rich reply: In-Reply-To / References + safe markdown HTML.
    res = client.post("/inbox/conv-email/messages", headers=headers, json={
        "body": "**Hello**\n- first\n- second\n[site](https://example.com)",
        "body_format": "rich",
        "reply_mode": "reply",
    })
    assert res.status_code == 201, res.text
    assert captured["recipient"] == "buyer@acme.test"
    assert captured["in_reply_to"] == "<inbound-1@acme.test>"
    assert captured["references"] == ["<inbound-1@acme.test>"]
    assert "<strong>Hello</strong>" in captured["body_html"]
    assert "<li>first</li>" in captured["body_html"]
    assert '<a href="https://example.com"' in captured["body_html"]
    assert captured["body_text"].startswith("**Hello**")
    assert res.json()["status"] == "sent"

    # Reply-all with CC; threading headers still present.
    res = client.post("/inbox/conv-email/messages", headers=headers, json={
        "body": "Sharing with the team", "reply_mode": "reply_all",
        "cc": ["teammate@acme.test"],
    })
    assert res.status_code == 201, res.text
    assert captured["cc"] == ["teammate@acme.test"]
    assert captured["in_reply_to"] == "<inbound-1@acme.test>"

    # Forward: new recipient list, no In-Reply-To, Fwd: subject.
    res = client.post("/inbox/conv-email/messages", headers=headers, json={
        "body": "FYI", "reply_mode": "forward",
        "forward_to": ["partner@other.test", "boss@org.test"],
    })
    assert res.status_code == 201, res.text
    assert captured["recipient"] == "partner@other.test"
    assert captured["cc"] == ["boss@org.test"]
    assert captured["subject"].startswith("Fwd: ")
    assert captured["in_reply_to"] is None
    assert captured["references"] is None

    # Forward validation and consent.
    bad = client.post("/inbox/conv-email/messages", headers=headers, json={
        "body": "x", "reply_mode": "forward", "forward_to": ["not-an-email"],
    })
    assert bad.status_code == 400
    with composer_db() as s:
        s.add(ChannelConsent(organization_id="org-cmp", channel="email",
                             address="optedout@other.test", status="opted_out"))
        s.commit()
    blocked = client.post("/inbox/conv-email/messages", headers=headers, json={
        "body": "x", "reply_mode": "forward", "forward_to": ["optedout@other.test"],
    })
    assert blocked.status_code == 409
    # Forward is email-only.
    wrong_channel = client.post("/inbox/conv-wa/messages", headers=headers, json={
        "body": "x", "reply_mode": "forward", "forward_to": ["a@b.test"],
    })
    assert wrong_channel.status_code == 400


def test_whatsapp_interactive_and_media_sends(composer_db, monkeypatch):
    wa_calls = {}

    class FakeWhatsApp:
        def __init__(self, phone_number_id, access_token):
            wa_calls["init"] = (phone_number_id, access_token)

        def send_interactive(self, to, interactive):
            wa_calls["interactive"] = (to, interactive)
            return {"message_id": "wamid.interactive"}

        def upload_media(self, content, mime_type, file_name):
            wa_calls["upload"] = (content, mime_type, file_name)
            return "MEDIA_1"

        def send_media(self, to, media_type, media, *, caption=None):
            wa_calls["media"] = (to, media_type, media, caption)
            return {"message_id": "wamid.media"}

        def send_text(self, to, body, **kwargs):
            wa_calls["text"] = (to, body)
            return {"message_id": "wamid.text"}

    monkeypatch.setattr(conv_service, "WhatsAppClient", FakeWhatsApp)
    client = TestClient(app)
    headers = _headers()

    res = client.post("/inbox/conv-wa/messages", headers=headers, json={
        "body": "Pick one", "interactive_buttons": ["Yes", "No"],
    })
    assert res.status_code == 201, res.text
    assert wa_calls["init"] == ("PHONE_CMP", "tok")
    to, interactive = wa_calls["interactive"]
    assert to == "+15550001234"
    assert interactive["type"] == "button"
    assert [b["reply"]["title"] for b in interactive["action"]["buttons"]] == ["Yes", "No"]

    bad = client.post("/inbox/conv-wa/messages", headers=headers, json={
        "body": "x", "interactive_buttons": ["This title is far too long"],
    })
    assert bad.status_code == 400

    monkeypatch.setattr(
        conv_service, "_load_outbound_attachments",
        lambda session, org, ids: [{
            "filename": "quote.png", "content_type": "image/png",
            "content": b"\x89PNG\r\n\x1a\n",
        }],
    )
    res = client.post("/inbox/conv-wa/messages", headers=headers, json={
        "body": "Your quote", "attachment_ids": ["att-1"],
    })
    assert res.status_code == 201, res.text
    assert wa_calls["upload"] == (b"\x89PNG\r\n\x1a\n", "image/png", "quote.png")
    assert wa_calls["media"] == ("+15550001234", "image", {"id": "MEDIA_1"}, "Your quote")

    too_many = client.post("/inbox/conv-wa/messages", headers=headers, json={
        "body": "x", "attachment_ids": ["a", "b"],
    })
    assert too_many.status_code == 400
    # Template cannot carry media.
    conflict = client.post("/inbox/conv-wa/messages", headers=headers, json={
        "body": "x", "template_name": "hello", "attachment_ids": ["a"],
    })
    assert conflict.status_code == 400
