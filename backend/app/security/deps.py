"""Authentication and multi-tenant authorization dependencies for FastAPI."""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.models import (
    Organization,
    OrganizationMembership,
    ParticipantProfile,
    User,
    UserSession,
)
from app.security.tokens import hash_session_token

SESSION_COOKIE_NAME = "qf_session"


@dataclass
class AuthContext:
    user: User
    session: UserSession
    membership: OrganizationMembership | None
    organization: Organization | None
    organization_id: int | None
    participant: ParticipantProfile | None


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    qf_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> AuthContext:
    """Resolve and validate the current authenticated user and their server-derived organization."""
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

    membership = None
    if session.active_organization_id is not None:
        membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.organization_id == session.active_organization_id,
                OrganizationMembership.is_active == True,  # noqa: E712
            )
        )
    if membership is None:
        membership = db.scalar(
            select(OrganizationMembership)
            .where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.is_active == True,  # noqa: E712
            )
            .order_by(OrganizationMembership.id.asc())
        )
    org = db.get(Organization, membership.organization_id) if membership else None

    participant = None
    if org is not None:
        participant = db.scalar(
            select(ParticipantProfile).where(
                ParticipantProfile.user_id == user.id,
                ParticipantProfile.organization_id == org.id,
            )
        )
    if participant is None and user.role == "participant":
        participant = db.scalar(
            select(ParticipantProfile)
            .where(ParticipantProfile.user_id == user.id)
            .order_by(ParticipantProfile.id.asc())
        )
        if org is None and participant is not None:
            org = db.get(Organization, participant.organization_id)

    org_id = org.id if org else None
    request.state.auth_user_id = user.id
    request.state.auth_org_id = org_id
    return AuthContext(
        user=user,
        session=session,
        membership=membership,
        organization=org,
        organization_id=org_id,
        participant=participant,
    )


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
    """Require organization owner or administrator membership in active organization."""
    if (
        auth.organization_id is None
        or auth.membership is None
        or auth.membership.role not in ("owner", "admin")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Organization administrator privileges required."},
        )
    return auth


def require_admin_csrf(auth: AuthContext = Depends(require_csrf)) -> AuthContext:
    """Require organization owner/admin membership and valid CSRF token."""
    return require_admin(auth)


def require_participant(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Require participant profile in the active organization."""
    if auth.participant is None or auth.organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Participant profile required."},
        )
    return auth


def require_participant_csrf(auth: AuthContext = Depends(require_csrf)) -> AuthContext:
    """Require participant role and valid CSRF token."""
    return require_participant(auth)
