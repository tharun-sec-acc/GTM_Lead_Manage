"""Unified customer context: communication identities, facts, briefings.

These models are *projections/links* — they never duplicate authoritative
CRM records. A CommunicationIdentity maps a channel address (E.164 phone,
email, WhatsApp/IG/Messenger id) to at most one lead/contact per org.
"""
