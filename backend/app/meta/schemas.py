"""Request models for the Meta (Facebook Login) integration."""

from pydantic import BaseModel, Field


class MetaWhatsappAssetRequest(BaseModel):
    """Register a WhatsApp Cloud API sender after Embedded Signup / Business Manager."""

    phone_number_id: str = Field(min_length=5, max_length=60)
    waba_id: str | None = Field(default=None, max_length=60)
    display_name: str | None = Field(default=None, max_length=200)
