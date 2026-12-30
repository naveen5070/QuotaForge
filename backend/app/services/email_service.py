"""Email delivery service with optional SMTP and local dev/test inbox."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import LocalEmailMessage

logger = logging.getLogger(__name__)


def send_transactional_email(
    db: Session,
    *,
    organization_id: int | None,
    to_email: str,
    subject: str,
    body_text: str,
    action_url: str | None = None,
    category: str = "general",
) -> bool:
    """Send an email via SMTP if configured, and record in local dev inbox when enabled.

    Returns True if delivery succeeded (or SMTP is unconfigured and dev inbox handled it),
    and False if SMTP delivery raised an error (logged safely without secrets or tokens).
    """
    settings = get_settings()

    if settings.dev_inbox_allowed:
        db.add(
            LocalEmailMessage(
                organization_id=organization_id,
                to_email=to_email.lower().strip(),
                subject=subject,
                body_text=body_text,
                action_url=action_url,
                category=category,
            )
        )
        db.flush()

    if settings.smtp_host:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(body_text)
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                if settings.smtp_username:
                    server.login(settings.smtp_username, settings.smtp_password)
                server.send_message(msg)
        except Exception as exc:
            logger.warning(
                "SMTP email delivery failed (category=%s, host=%s, err_type=%s)",
                category,
                settings.smtp_host,
                type(exc).__name__,
            )
            return False
    return True
