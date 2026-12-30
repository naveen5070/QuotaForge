"""Administrative and security audit event recording."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.security.redaction import redact_dict


def record_audit_event(
    db: Session,
    *,
    organization_id: int | None = None,
    actor_user_id: int | None,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: str | int,
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditEvent:
    """Persist a redacted, tenant-scoped audit event."""
    event = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata_json=redact_dict(metadata or {}),
        ip_address=ip_address,
    )
    db.add(event)
    return event
