"""Authentication and session management endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.models import (
    Organization,
    OrganizationMembership,
    ParticipantProfile,
    Program,
    User,
    UserSession,
)
from app.security.deps import AuthContext, SESSION_COOKIE_NAME, get_auth_context, require_csrf
from app.security.passwords import verify_password
from app.security.tokens import generate_session_tokens, hash_session_token
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str


class DemoLoginRequest(BaseModel):
    role: str


class SwitchOrganizationRequest(BaseModel):
    organization_id: int = Field(ge=1)


def build_user_payload(
    db: Session,
    *,
    user: User,
    csrf_token: str,
    active_organization_id: int | None = None,
) -> dict:
    settings = get_settings()
    all_memberships = db.scalars(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active == True,  # noqa: E712
        )
        .order_by(OrganizationMembership.id.asc())
    ).all()
    membership = None
    if active_organization_id is not None:
        membership = next(
            (m for m in all_memberships if m.organization_id == active_organization_id), None
        )
    if membership is None and all_memberships:
        membership = all_memberships[0]
    org = db.get(Organization, membership.organization_id) if membership else None

    effective_role = (
        "admin"
        if (membership and membership.role in ("owner", "admin"))
        else ("participant" if membership else user.role)
    )

    participant_info = None
    if org is not None:
        prof = db.scalar(
            select(ParticipantProfile).where(
                ParticipantProfile.user_id == user.id,
                ParticipantProfile.organization_id == org.id,
            )
        )
        if prof:
            prog = db.get(Program, prof.program_id)
            participant_info = {
                "participant_id": prof.id,
                "program_id": prof.program_id,
                "program_name": prog.name if prog else "",
                "status": prof.status,
            }

    memberships_list = []
    for m in all_memberships:
        m_org = db.get(Organization, m.organization_id)
        if m_org is None:
            continue
        memberships_list.append(
            {
                "organization_id": m_org.id,
                "name": m_org.name,
                "slug": m_org.slug,
                "is_demo": m_org.is_demo,
                "operating_mode": m_org.operating_mode,
                "role": m.role,
            }
        )

    org_info = None
    if org is not None:
        org_info = {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "is_demo": org.is_demo,
            "operating_mode": org.operating_mode,
            "intended_use": org.intended_use,
            "expected_participants": org.expected_participants,
            "timezone": org.timezone,
            "onboarding_step": org.onboarding_step,
            "onboarding_completed": org.onboarding_completed_at is not None,
            "membership_role": membership.role if membership else effective_role,
        }

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "role": effective_role,
            "is_platform_admin": bool(user.is_platform_admin),
            "email_verified": user.email_verified,
            "notification_prefs": user.notification_prefs_json,
            "participant": participant_info,
            "organization": org_info,
            "memberships": memberships_list,
        },
        "csrf_token": csrf_token,
        "operating_mode": settings.operating_mode,
        "is_demo_mode": settings.is_demo_mode,
        "allow_self_registration": settings.allow_self_registration,
        "dev_inbox_enabled": settings.dev_inbox_allowed,
    }


def create_session_response(
    db: Session,
    *,
    user: User,
    request: Request,
    response: Response,
    login_method: str,
    active_organization_id: int | None = None,
) -> dict:
    settings = get_settings()
    raw_token, token_hash, csrf_token = generate_session_tokens()
    expires_at = utcnow() + timedelta(hours=settings.session_ttl_hours)

    membership = None
    if active_organization_id is not None:
        membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.organization_id == active_organization_id,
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
    org_id = membership.organization_id if membership else None

    session = UserSession(
        user_id=user.id,
        active_organization_id=org_id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        expires_at=expires_at,
        ip_address=request.client.host if request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:250],
    )
    db.add(session)
    record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=user.id,
        actor_role=membership.role if membership else user.role,
        action="auth.login",
        target_type="user",
        target_id=user.id,
        metadata={"method": login_method, "email": user.email},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )

    return build_user_payload(
        db, user=user, csrf_token=csrf_token, active_organization_id=org_id
    )


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_credentials", "message": "Invalid email or password."},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "account_disabled", "message": "This account has been disabled."},
        )
    return create_session_response(
        db, user=user, request=request, response=response, login_method="password"
    )


@router.post("/demo-login")
def demo_login(
    payload: DemoLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    """One-click role switcher available exclusively for Demo Organization accounts in DEMO mode."""
    settings = get_settings()
    if not settings.is_demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "demo_disabled", "message": "Demo login is disabled in live mode."},
        )

    demo_org = db.scalar(select(Organization).where(Organization.is_demo == True).limit(1))  # noqa: E712
    if demo_org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "demo_org_missing", "message": "Demo organization not seeded yet."},
        )

    role = payload.role.lower().strip()
    if role == "admin":
        user = db.scalar(
            select(User)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .where(
                OrganizationMembership.organization_id == demo_org.id,
                User.email == "admin@quotaforge.local",
            )
        )
    elif role == "participant":
        user = db.scalar(
            select(User)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .where(
                OrganizationMembership.organization_id == demo_org.id,
                User.email == "maya.patel@demo.quotaforge.local",
            )
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_role", "message": "Role must be 'admin' or 'participant'."},
        )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "demo_user_missing", "message": "Demo user not seeded yet."},
        )
    return create_session_response(
        db, user=user, request=request, response=response, login_method="demo_switch"
    )


@router.post("/logout")
def logout(
    response: Response,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    auth.session.revoked_at = utcnow()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role=auth.user.role,
        action="auth.logout",
        target_type="user",
        target_id=auth.user.id,
    )
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.post("/switch-organization")
def switch_organization(
    payload: SwitchOrganizationRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    """Switch the authenticated session's active organization to another authorized membership."""
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.user_id == auth.user.id,
            OrganizationMembership.organization_id == payload.organization_id,
            OrganizationMembership.is_active == True,  # noqa: E712
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not an active member of that organization.",
        )
    auth.session.active_organization_id = membership.organization_id
    record_audit_event(
        db,
        organization_id=membership.organization_id,
        actor_user_id=auth.user.id,
        actor_role=membership.role,
        action="auth.switch_organization",
        target_type="organization",
        target_id=membership.organization_id,
    )
    db.commit()
    return build_user_payload(
        db,
        user=auth.user,
        csrf_token=auth.session.csrf_token,
        active_organization_id=membership.organization_id,
    )


@router.get("/me")
def me(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    return build_user_payload(
        db,
        user=auth.user,
        csrf_token=auth.session.csrf_token,
        active_organization_id=auth.organization_id,
    )


@router.get("/session")
def get_session_status(
    db: Session = Depends(get_db),
    qf_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict:
    """Non-throwing session status endpoint for browser bootstrap without 401 console noise."""
    settings = get_settings()
    if qf_session:
        token_hash = hash_session_token(qf_session)
        session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
        now = utcnow()
        if (
            session is not None
            and session.revoked_at is None
            and (ensure_utc(session.expires_at) or now) > now
        ):
            user = db.get(User, session.user_id)
            if user is not None and user.is_active:
                payload = build_user_payload(
                    db,
                    user=user,
                    csrf_token=session.csrf_token,
                    active_organization_id=session.active_organization_id,
                )
                payload["authenticated"] = True
                return payload

    return {
        "authenticated": False,
        "user": None,
        "csrf_token": "",
        "operating_mode": settings.operating_mode,
        "is_demo_mode": settings.is_demo_mode,
        "allow_self_registration": settings.allow_self_registration,
        "dev_inbox_enabled": settings.dev_inbox_allowed,
    }
