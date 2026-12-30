"""Self-service organization registration, email verification, password recovery, and profile endpoints."""

from __future__ import annotations

import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounting.ledger import allocate_or_adjust_budget
from app.api.auth import create_session_response
from app.core.config import get_settings
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.rate_limiter import RateLimitCheck, RateLimitExceededError, rate_limiter
from app.models import (
    AuthActionToken,
    LocalEmailMessage,
    Organization,
    OrganizationMembership,
    User,
    UserSession,
)
from app.security.deps import AuthContext, get_auth_context, require_csrf
from app.security.passwords import hash_password, verify_password
from app.security.tokens import hash_session_token
from app.services.audit import record_audit_event
from app.services.email_service import send_transactional_email

router = APIRouter(prefix="/api/auth", tags=["Self-Service Auth & Recovery"])

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _validate_password_strength(pw: str) -> str:
    if len(pw) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if not any(c.islower() for c in pw) or not any(c.isupper() for c in pw) or not any(c.isdigit() for c in pw):
        raise ValueError("Password must include uppercase, lowercase, and at least one digit.")
    return pw


def _slugify_org(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "organization"


class RegisterOrganizationRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=4, max_length=255)
    organization_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def norm_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("password")
    @classmethod
    def check_pw(cls, v: str) -> str:
        return _validate_password_strength(v)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_pw(cls, v: str) -> str:
        return _validate_password_strength(v)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_pw(cls, v: str) -> str:
        return _validate_password_strength(v)


class UpdateProfileRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    notification_prefs: dict | None = None


def _issue_action_token(
    db: Session, *, user_id: int, purpose: str, ttl_hours: int
) -> str:
    now = utcnow()
    # Invalidate previous unused tokens for the same user & purpose
    db.execute(
        update(AuthActionToken)
        .where(
            AuthActionToken.user_id == user_id,
            AuthActionToken.purpose == purpose,
            AuthActionToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthActionToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_session_token(raw),
            expires_at=now + timedelta(hours=ttl_hours),
        )
    )
    db.flush()
    return raw


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_organization(
    payload: RegisterOrganizationRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    """Create a new independent organization and owner account atomically."""
    settings = get_settings()
    if not settings.allow_self_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-service organization registration is disabled on this deployment.",
        )

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    ip = request.client.host if request.client else "unknown"
    try:
        rate_limiter.check_and_consume(
            [RateLimitCheck(key=f"register:{ip}", limit=10, weight=1, limit_type="register_rpm")]
        )
    except RateLimitExceededError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    if db.scalar(select(User).where(User.email == payload.email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    base_slug = _slugify_org(payload.organization_name)
    slug = base_slug
    idx = 2
    while db.scalar(select(Organization).where(Organization.slug == slug)) is not None:
        slug = f"{base_slug}-{idx}"
        idx += 1

    try:
        org = Organization(
            name=payload.organization_name.strip(),
            slug=slug,
            is_demo=False,
            operating_mode="simulated",
            onboarding_step=1,
        )
        db.add(org)
        db.flush()

        # Zero real provider credits — no fictional financial data seeded
        allocate_or_adjust_budget(
            db,
            scope_type="organization",
            scope_id=org.id,
            delta_micros=0,
            description="Initial empty organization ledger ($0.00)",
            actor_user_id=None,
            entry_type="allocation",
        )

        # Role is ALWAYS assigned server-side ('admin' user + 'owner' org membership)
        user = User(
            email=payload.email,
            name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role="admin",
            is_active=True,
            email_verified=False,
        )
        db.add(user)
        db.flush()

        db.add(
            OrganizationMembership(
                organization_id=org.id,
                user_id=user.id,
                role="owner",
                is_active=True,
            )
        )
        raw_verify = _issue_action_token(db, user_id=user.id, purpose="email_verify", ttl_hours=24)
        verify_url = f"{settings.app_base_url}/verify-email?token={raw_verify}"
        send_transactional_email(
            db,
            organization_id=org.id,
            to_email=user.email,
            subject="Verify your QuotaForge email address",
            body_text=(
                f"Welcome to QuotaForge, {user.name}!\n\n"
                f"Verify your email for organization '{org.name}' by opening:\n{verify_url}\n"
            ),
            action_url=verify_url,
            category="verification",
        )
        record_audit_event(
            db,
            organization_id=org.id,
            actor_user_id=user.id,
            actor_role="owner",
            action="organization.register",
            target_type="organization",
            target_id=org.id,
            metadata={"slug": org.slug},
            ip_address=ip,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Registration conflicted with an existing account. Please try again.",
        ) from exc

    return create_session_response(
        db, user=user, request=request, response=response, login_method="registration"
    )


@router.post("/verify-email")
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
) -> dict:
    now = utcnow()
    t_hash = hash_session_token(payload.token.strip())
    claim = db.execute(
        update(AuthActionToken)
        .where(
            AuthActionToken.token_hash == t_hash,
            AuthActionToken.purpose == "email_verify",
            AuthActionToken.used_at.is_(None),
            AuthActionToken.expires_at > now,
        )
        .values(used_at=now)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=400, detail="Verification link is invalid, expired, or already used."
        )

    tok = db.scalar(select(AuthActionToken).where(AuthActionToken.token_hash == t_hash))
    assert tok is not None
    user = db.get(User, tok.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    user.email_verified = True
    user.email_verified_at = now
    mem = db.scalar(
        select(OrganizationMembership)
        .where(OrganizationMembership.user_id == user.id, OrganizationMembership.is_active == True)  # noqa: E712
        .order_by(OrganizationMembership.id.asc())
    )
    record_audit_event(
        db,
        organization_id=mem.organization_id if mem else None,
        actor_user_id=user.id,
        actor_role=mem.role if mem else user.role,
        action="auth.email_verified",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    return {"status": "verified", "email": user.email}


@router.post("/resend-verification")
def resend_verification(
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    if auth.user.email_verified:
        return {"status": "already_verified"}

    try:
        rate_limiter.check_and_consume(
            [RateLimitCheck(key=f"resend:{auth.user.id}", limit=3, weight=1, limit_type="resend_rpm")]
        )
    except RateLimitExceededError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    settings = get_settings()
    raw_verify = _issue_action_token(db, user_id=auth.user.id, purpose="email_verify", ttl_hours=24)
    verify_url = f"{settings.app_base_url}/verify-email?token={raw_verify}"
    send_transactional_email(
        db,
        organization_id=auth.organization_id,
        to_email=auth.user.email,
        subject="Verify your QuotaForge email address",
        body_text=f"Verify your email by opening:\n{verify_url}\n",
        action_url=verify_url,
        category="verification",
    )
    db.commit()
    return {"status": "sent"}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Always returns a generic response to prevent account enumeration."""
    ip = request.client.host if request.client else "unknown"
    try:
        rate_limiter.check_and_consume(
            [RateLimitCheck(key=f"forgot:{ip}", limit=10, weight=1, limit_type="forgot_rpm")]
        )
    except RateLimitExceededError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and user.is_active:
        settings = get_settings()
        raw_reset = _issue_action_token(db, user_id=user.id, purpose="password_reset", ttl_hours=1)
        reset_url = f"{settings.app_base_url}/reset-password?token={raw_reset}"
        send_transactional_email(
            db,
            organization_id=None,
            to_email=user.email,
            subject="Reset your QuotaForge password",
            body_text=(
                f"Hello {user.name},\n\n"
                f"Use this single-use link (valid for 1 hour) to reset your password:\n{reset_url}\n"
            ),
            action_url=reset_url,
            category="password_reset",
        )
        db.commit()

    return {
        "status": "ok",
        "message": "If an account with that email exists, a password reset link has been sent.",
    }


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> dict:
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    now = utcnow()
    t_hash = hash_session_token(payload.token.strip())
    claim = db.execute(
        update(AuthActionToken)
        .where(
            AuthActionToken.token_hash == t_hash,
            AuthActionToken.purpose == "password_reset",
            AuthActionToken.used_at.is_(None),
            AuthActionToken.expires_at > now,
        )
        .values(used_at=now)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=400, detail="Password reset link is invalid, expired, or already used."
        )

    tok = db.scalar(select(AuthActionToken).where(AuthActionToken.token_hash == t_hash))
    assert tok is not None
    user = db.get(User, tok.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    # Invalidate all existing sessions after password reset
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    mem = db.scalar(
        select(OrganizationMembership)
        .where(OrganizationMembership.user_id == user.id, OrganizationMembership.is_active == True)  # noqa: E712
        .order_by(OrganizationMembership.id.asc())
    )
    record_audit_event(
        db,
        organization_id=mem.organization_id if mem else None,
        actor_user_id=user.id,
        actor_role=mem.role if mem else user.role,
        action="auth.password_reset",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    return {"status": "password_reset"}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, auth.user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New passwords do not match.")

    now = utcnow()
    auth.user.password_hash = hash_password(payload.new_password)
    # Revoke all other sessions
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == auth.user.id,
            UserSession.id != auth.session.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role=auth.user.role,
        action="auth.password_changed",
        target_type="user",
        target_id=auth.user.id,
    )
    db.commit()
    return {"status": "password_changed"}


@router.patch("/profile")
def update_profile(
    payload: UpdateProfileRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    if payload.name is not None:
        auth.user.name = payload.name.strip()
    if payload.notification_prefs is not None:
        auth.user.notification_prefs_json = payload.notification_prefs
    db.commit()
    return {
        "name": auth.user.name,
        "notification_prefs": auth.user.notification_prefs_json,
    }


@router.get("/sessions")
def list_active_sessions(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    now = utcnow()
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == auth.user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc())
    ).all()
    items = []
    for s in rows:
        exp = ensure_utc(s.expires_at) or now
        if exp <= now:
            continue
        items.append(
            {
                "id": s.id,
                "is_current": s.id == auth.session.id,
                "ip_address": s.ip_address,
                "user_agent": s.user_agent,
                "created_at": s.created_at.isoformat(),
                "expires_at": exp.isoformat(),
            }
        )
    return {"items": items}


@router.post("/sessions/revoke-others")
def revoke_other_sessions(
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    now = utcnow()
    res = db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == auth.user.id,
            UserSession.id != auth.session.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.commit()
    return {"revoked_count": res.rowcount or 0}


@router.get("/dev-inbox")
def get_dev_email_inbox(
    request: Request,
    email: str | None = Query(default=None),
    qf_session: str | None = Cookie(default=None, alias="qf_session"),
    db: Session = Depends(get_db),
) -> dict:
    """Local development/testing email inbox.

    Never available in production. Restricted to loopback clients and requires an
    authenticated session (scoped to that user/org) unless DEV_INBOX_ALLOW_UNAUTH=true
    is explicitly enabled for isolated local testing.
    """
    settings = get_settings()
    if not settings.dev_inbox_allowed:
        raise HTTPException(status_code=404, detail="Dev inbox is disabled.")

    client_host = (request.client.host if request.client else "").lower()
    if client_host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(status_code=403, detail="Dev inbox is restricted to loopback requests.")

    auth_user: User | None = None
    auth_org_id: int | None = None
    if qf_session:
        token_hash = hash_session_token(qf_session)
        sess = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
        now = utcnow()
        if sess is not None and sess.revoked_at is None and (ensure_utc(sess.expires_at) or now) > now:
            u = db.get(User, sess.user_id)
            if u is not None and u.is_active:
                auth_user = u
                membership = db.scalar(
                    select(OrganizationMembership)
                    .where(
                        OrganizationMembership.user_id == u.id,
                        OrganizationMembership.is_active == True,  # noqa: E712
                    )
                    .order_by(OrganizationMembership.id.asc())
                )
                auth_org_id = sess.active_organization_id or (
                    membership.organization_id if membership else None
                )

    if auth_user is None and not settings.dev_inbox_allow_unauth:
        raise HTTPException(
            status_code=401,
            detail="Authentication required to inspect local dev inbox.",
        )

    stmt = select(LocalEmailMessage).order_by(LocalEmailMessage.created_at.desc()).limit(50)
    if auth_user is not None and not settings.dev_inbox_allow_unauth:
        if auth_user.role == "admin" and auth_org_id is not None:
            stmt = (
                select(LocalEmailMessage)
                .where(
                    (LocalEmailMessage.to_email == auth_user.email)
                    | (LocalEmailMessage.organization_id == auth_org_id)
                )
                .order_by(LocalEmailMessage.created_at.desc())
                .limit(50)
            )
        else:
            stmt = (
                select(LocalEmailMessage)
                .where(LocalEmailMessage.to_email == auth_user.email)
                .order_by(LocalEmailMessage.created_at.desc())
                .limit(20)
            )

    if email and email.strip():
        target = email.strip().lower()
        if auth_user is not None and not settings.dev_inbox_allow_unauth and target != auth_user.email:
            # Restrict arbitrary email lookup to the caller's own org messages
            stmt = (
                select(LocalEmailMessage)
                .where(
                    LocalEmailMessage.to_email == target,
                    LocalEmailMessage.organization_id == auth_org_id,
                )
                .order_by(LocalEmailMessage.created_at.desc())
                .limit(20)
            )
        else:
            stmt = (
                select(LocalEmailMessage)
                .where(LocalEmailMessage.to_email == target)
                .order_by(LocalEmailMessage.created_at.desc())
                .limit(20)
            )

    rows = db.scalars(stmt).all()
    return {
        "items": [
            {
                "id": m.id,
                "to_email": m.to_email,
                "subject": m.subject,
                "body_text": m.body_text,
                "action_url": m.action_url,
                "category": m.category,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ]
    }
