"""JWT Authentication and Role-Based Access Control (RBAC) dependencies."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status

from config import settings

VALID_ROLES = ("recruiter", "manager", "compliance", "employee", "admin")


@dataclass(frozen=True)
class AuthUser:
    user_id: str
    full_name: str
    role: str


def create_access_token(*, user_id: str, full_name: str, role: str, expires_hours: int = 24) -> str:
    """Issue a signed HS256 JWT token for an AlignGuard role."""
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "name": full_name,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> AuthUser:
    """Verify and decode a Bearer JWT."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        role = payload.get("role", "")
        if role not in VALID_ROLES:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token role")
        return AuthUser(
            user_id=str(payload["sub"]),
            full_name=str(payload.get("name", payload["sub"])),
            role=role,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc


def get_current_user(
    authorization: str | None = Header(default=None),
    x_alignguard_role: str | None = Header(default=None),
    x_alignguard_user: str | None = Header(default=None),
) -> AuthUser:
    """
    Resolve the caller's identity and role.
    - If a Bearer token is supplied, always verify it.
    - When `ALIGNGUARD_AUTH_REQUIRED=true`, missing Bearer token returns 401.
    - When `ALIGNGUARD_AUTH_REQUIRED=false` (local dev mode), accepts optional X-AlignGuard-Role header
      or defaults to an admin workspace session.
    """
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        return decode_access_token(token)

    if settings.auth_required:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    role = x_alignguard_role if x_alignguard_role in VALID_ROLES else "admin"
    user = x_alignguard_user or f"dev-{role}"
    return AuthUser(user_id=user, full_name=user, role=role)


def require_roles(*allowed_roles: str):
    """FastAPI dependency enforcing RBAC role authorization."""

    def _checker(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if user.role == "admin" or user.role in allowed_roles:
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role}' is not permitted for this action (requires {', '.join(allowed_roles)}).",
        )

    return _checker
