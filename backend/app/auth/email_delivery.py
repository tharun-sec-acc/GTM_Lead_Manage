"""Transactional email delivery for authentication flows.

Sending is best-effort: a mail failure is logged and reported to the caller but
never blocks registration or verification requests, so an SMTP outage cannot
lock users out of the platform permanently.
"""

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage as MimeMessage

from app.config import settings

logger = logging.getLogger(__name__)

BRAND_NAME = "InsightPilots"
VERIFICATION_TOKEN_TTL_HOURS = 24


def build_verification_link(token: str) -> str:
    base = (settings.app_public_url or "http://localhost:3000").rstrip("/")
    return f"{base}/verify-email?token={token}"


def _render_verification_email(full_name: str, link: str) -> tuple[str, str]:
    safe_name = html.escape(full_name.strip() or "there")
    safe_link = html.escape(link, quote=True)

    text = (
        f"Hi {full_name.strip() or 'there'},\n\n"
        f"Confirm your email address to activate your {BRAND_NAME} workspace.\n\n"
        f"{link}\n\n"
        f"This link expires in {VERIFICATION_TOKEN_TTL_HOURS} hours. "
        f"If you did not create this account, you can ignore this email.\n\n"
        f"Team {BRAND_NAME}\n"
    )

    markup = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="margin:0;padding:0;background-color:#f1f5f9;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;">Confirm your email address to activate your {BRAND_NAME} workspace.</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#f1f5f9;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background-color:#ffffff;border-radius:14px;border:1px solid #e2e8f0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
          <tr>
            <td style="padding:28px 32px 0 32px;">
              <div style="font-size:18px;font-weight:700;color:#0f172a;letter-spacing:-0.01em;">{BRAND_NAME}</div>
              <div style="font-size:12px;color:#64748b;margin-top:2px;">Sales intelligence platform</div>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 32px 0 32px;">
              <h1 style="font-size:20px;line-height:1.35;color:#0f172a;margin:0 0 12px 0;">Confirm your email address</h1>
              <p style="font-size:14px;line-height:1.6;color:#334155;margin:0 0 20px 0;">
                Hi {safe_name}, welcome to {BRAND_NAME}. Verify this address to finish setting up your workspace.
              </p>
              <a href="{safe_link}" style="display:inline-block;background-color:#4f46e5;color:#ffffff;text-decoration:none;font-size:14px;font-weight:600;padding:11px 20px;border-radius:8px;">
                Verify email address
              </a>
              <p style="font-size:12px;line-height:1.6;color:#64748b;margin:20px 0 0 0;">
                This link expires in {VERIFICATION_TOKEN_TTL_HOURS} hours. If the button does not work, copy this address into your browser:
              </p>
              <p style="font-size:12px;line-height:1.6;color:#4f46e5;word-break:break-all;margin:6px 0 0 0;">{safe_link}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 32px 28px 32px;">
              <div style="border-top:1px solid #e2e8f0;padding-top:16px;font-size:12px;line-height:1.6;color:#64748b;">
                You received this email because an account was created with this address. If that was not you, no action is required.
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
    return text, markup


def send_verification_email(to_email: str, full_name: str, token: str) -> bool:
    """Send the address-verification email. Returns True when SMTP accepted it."""
    if not settings.mail_send_enabled or not settings.gmail_address or not settings.gmail_app_password:
        logger.warning("Verification email for %s was not sent: SMTP is not configured.", to_email)
        return False

    link = build_verification_link(token)
    text_body, html_body = _render_verification_email(full_name, link)
    message = MimeMessage()
    message["From"] = f"{BRAND_NAME} <{settings.gmail_address}>"
    message["To"] = to_email
    message["Subject"] = f"Verify your email for {BRAND_NAME}"
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    smtp = None
    try:
        smtp = smtplib.SMTP("smtp.gmail.com", 587, timeout=20)
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.gmail_address, settings.gmail_app_password)
        smtp.send_message(message)
        logger.info("Verification email sent to %s", to_email)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("Verification email to %s failed: %s: %s", to_email, type(exc).__name__, exc)
        return False
    finally:
        if smtp is not None:
            try:
                smtp.quit()
            except (smtplib.SMTPException, OSError):
                pass
