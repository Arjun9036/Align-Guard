"""Notification dispatcher persisting NotificationLog and optionally sending Email / Slack webhooks."""

import logging

import httpx
from sqlalchemy.orm import Session

from config import settings
from db.models.governance import NotificationLog

logger = logging.getLogger(__name__)


def dispatch_notification(
    db: Session,
    *,
    recipient_email: str,
    recipient_role: str,
    channel: str,
    subject: str,
    body: str,
    related_entity_id: str | None = None,
) -> NotificationLog:
    """Persist notification record and deliver via Slack or Resend email webhook if configured."""
    entry = NotificationLog(
        recipient_email=recipient_email,
        recipient_role=recipient_role,
        channel=channel,
        subject=subject,
        body=body,
        related_entity_id=related_entity_id,
    )
    db.add(entry)

    try:
        if channel == "slack" and settings.slack_webhook_url:
            httpx.post(
                settings.slack_webhook_url,
                json={"text": f"*{subject}*\n{body}"},
                timeout=10.0,
            ).raise_for_status()
        elif channel == "email" and settings.resend_api_key:
            httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json={
                    "from": settings.email_from,
                    "to": [recipient_email],
                    "subject": subject,
                    "text": body,
                },
                timeout=10.0,
            ).raise_for_status()
    except Exception as exc:
        logger.warning("External notification delivery failed (%s); persisted in NotificationLog.", exc)

    return entry
