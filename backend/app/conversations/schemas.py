"""Request models for the omnichannel inbox."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Channel = Literal["email", "whatsapp", "sms", "instagram", "linkedin", "messenger", "web_chat"]


class AccountCreate(BaseModel):
    channel: Literal["whatsapp", "sms", "instagram", "linkedin", "messenger"]
    provider: str = Field(min_length=1, max_length=40)
    sender_id: str | None = Field(default=None, max_length=120)
    display_name: str | None = Field(default=None, max_length=200)
    credentials: dict[str, str] | None = None
    config: dict[str, Any] | None = None


class ConversationCreate(BaseModel):
    channel: Channel
    lead_id: str | None = None
    subject: str | None = Field(default=None, max_length=300)
    assignee_id: str | None = None
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    tags: list[str] = Field(default_factory=list)
    team: str | None = Field(default=None, max_length=120)


class ReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=8000)
    subject: str | None = Field(default=None, max_length=300)
    template_name: str | None = Field(default=None, max_length=120)
    template_language: str | None = Field(default=None, max_length=20)
    # Meta template components, e.g. [{"type":"body","parameters":[{"type":"text","text":"Ada"}]}]
    template_components: list[dict[str, Any]] | None = None
    # Email-only fields; ignored by other channels.
    cc: list[str] | None = Field(default=None, max_length=20)
    bcc: list[str] | None = Field(default=None, max_length=20)
    reply_mode: Literal["reply", "reply_all", "forward"] = "reply"
    forward_to: list[str] | None = Field(default=None, max_length=10)
    body_format: Literal["text", "rich"] = "text"
    # WhatsApp interactive quick-reply buttons (1-3 titles, max 20 chars each).
    interactive_buttons: list[str] | None = Field(default=None, max_length=3)
    # IDs of previously uploaded standalone EmailAttachment rows (email, or a
    # single image/document for WhatsApp).
    attachment_ids: list[str] | None = Field(default=None, max_length=10)


class NoteRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class ConversationUpdate(BaseModel):
    assignee_id: str | None = None
    status: Literal["open", "pending", "resolved", "snoozed"] | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    team: str | None = Field(default=None, max_length=120)
    tags: list[str] | None = None
    snoozed_until: datetime | None = None


class ConversationSnoozeRequest(BaseModel):
    snoozed_until: datetime


class ConversationBulkRequest(BaseModel):
    conversation_ids: list[str] = Field(min_length=1, max_length=500)
    action: Literal[
        "assign", "unassign", "mark_read", "mark_unread",
        "resolve", "reopen", "snooze", "priority", "team", "add_tag", "remove_tag",
    ]
    assignee_id: str | None = None
    snoozed_until: datetime | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    team: str | None = Field(default=None, max_length=120)
    tag: str | None = Field(default=None, max_length=60)


class ConsentRequest(BaseModel):
    channel: Channel
    address: str = Field(min_length=3, max_length=320)
    status: Literal["opted_in", "opted_out"]
    source: str | None = Field(default=None, max_length=60)
    lead_id: str | None = None


class SmsInboundWebhook(BaseModel):
    """Inbound SMS from a configured provider's webhook."""

    from_number: str = Field(min_length=3, max_length=60)
    to_number: str | None = Field(default=None, max_length=60)
    body: str = Field(min_length=1, max_length=4000)
    provider_message_id: str | None = Field(default=None, max_length=200)
    key: str | None = Field(default=None, max_length=200)
