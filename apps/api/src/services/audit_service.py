"""Immutable Audit Log writer service."""

from sqlalchemy.orm import Session

from db.models.governance import AuditLog


def record_audit_event(
    db: Session,
    *,
    actor_id: str,
    actor_type: str,
    action: str,
    entity_type: str,
    entity_id: str,
    payload: dict | None = None,
) -> AuditLog:
    """Append an immutable audit log record inside the active transaction."""
    entry = AuditLog(
        actor_id=actor_id,
        actor_type=actor_type,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload_json=payload or {},
    )
    db.add(entry)
    return entry
