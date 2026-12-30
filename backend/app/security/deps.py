"""Authentication and authorization dependencies for FastAPI."""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.models import ParticipantProfile, User, UserSession
from app.security.tokens import hash_session_token

SESSION_COOKIE_NAME = "qf_session"


@dataclass
class AuthContext:
    user: User
    session: UserSession
    participant: ParticipantProfile | None


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    qf_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> AuthContext:
    """Resolve and validate the current authenticated user from HttpOnly session cookie."""
    if not qf_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthenticated", "message": "Authentication required."},
        )

    token_hash = hash_session_token(qf_session)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    now = utcnow()
    if (
        session is None
        or session.revoked_at is not None
        or (ensure_utc(session.expires_at) or now) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "session_expired", "message": "Session is invalid or expired."},
        )

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "account_inactive", "message": "Account is inactive."},
        )

    participant = None
    if user.role == "participant":
        participant = db.scalar(
            select(ParticipantProfile).where(ParticipantProfile.user_id == user.id)
        )

    request.state.auth_user_id = user.id
    return AuthContext(user=user, session=session, participant=participant)


def require_csrf(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthContext:
    """Enforce CSRF token validation on state-changing cookie-authenticated requests."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, auth.session.csrf_token):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "csrf_invalid", "message": "Invalid or missing CSRF token."},
            )
    return auth


def require_admin(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Require administrator role."""
    if auth.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Administrator privileges required."},
        )
    return auth


def require_admin_csrf(auth: AuthContext = Depends(require_csrf)) -> AuthContext:
    """Require administrator role and valid CSRF token."""
    if auth.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Administrator privileges required."},
        )
    return auth


def require_participant(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Require participant role with an active profile."""
    if auth.user.role != "participant" or auth.participant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Participant profile required."},
        )
    return auth


def require_participant_csrf(auth: AuthContext = Depends(require_csrf)) -> AuthContext:
    """Require participant role and valid CSRF token."""
    if auth.user.role != "participant" or auth.participant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Participant profile required."},
        )
    return auth
