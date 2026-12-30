"""Authentication and session management endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.database.session import get_db
from app.models import ParticipantProfile, Program, User, UserSession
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


def _create_session_response(
    db: Session,
    *,
    user: User,
    request: Request,
    response: Response,
    login_method: str,
) -> dict:
    settings = get_settings()
    raw_token, token_hash, csrf_token = generate_session_tokens()
    expires_at = utcnow() + timedelta(hours=settings.session_ttl_hours)

    session = UserSession(
        user_id=user.id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        expires_at=expires_at,
        ip_address=request.client.host if request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:250],
    )
    db.add(session)
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_role=user.role,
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

    return _build_user_payload(db, user=user, csrf_token=csrf_token)


def _build_user_payload(db: Session, *, user: User, csrf_token: str) -> dict:
    settings = get_settings()
    participant_info = None
    if user.role == "participant":
        prof = db.scalar(select(ParticipantProfile).where(ParticipantProfile.user_id == user.id))
        if prof:
            prog = db.get(Program, prof.program_id)
            participant_info = {
                "participant_id": prof.id,
                "program_id": prof.program_id,
                "program_name": prog.name if prog else "",
                "status": prof.status,
            }

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "participant": participant_info,
        },
        "csrf_token": csrf_token,
        "operating_mode": settings.operating_mode,
        "is_demo_mode": settings.is_demo_mode,
    }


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
    return _create_session_response(
        db, user=user, request=request, response=response, login_method="password"
    )


@router.post("/demo-login")
def demo_login(
    payload: DemoLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    """One-click role switcher available exclusively in DEMO mode."""
    settings = get_settings()
    if not settings.is_demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "demo_disabled", "message": "Demo login is disabled in live mode."},
        )

    role = payload.role.lower().strip()
    if role == "admin":
        user = db.scalar(select(User).where(User.email == "admin@quotaforge.local"))
    elif role == "participant":
        user = db.scalar(select(User).where(User.email == "maya.patel@demo.quotaforge.local"))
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
    return _create_session_response(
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
        actor_user_id=auth.user.id,
        actor_role=auth.user.role,
        action="auth.logout",
        target_type="user",
        target_id=auth.user.id,
    )
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.get("/me")
def me(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    return _build_user_payload(db, user=auth.user, csrf_token=auth.session.csrf_token)


@router.get("/session")
def get_session_status(
    db: Session = Depends(get_db),
    qf_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict:
    """Non-throwing session status endpoint for browser bootstrap without 401 console noise."""
    settings = get_settings()
    if qf_session:
        from app.core.time import ensure_utc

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
                payload = _build_user_payload(db, user=user, csrf_token=session.csrf_token)
                payload["authenticated"] = True
                return payload

    return {
        "authenticated": False,
        "user": None,
        "csrf_token": "",
        "operating_mode": settings.operating_mode,
        "is_demo_mode": settings.is_demo_mode,
    }
