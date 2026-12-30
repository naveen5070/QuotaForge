"""Secure single-use participant invitation endpoints."""

from __future__ import annotations

import re
import secrets
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.accounting.ledger import allocate_or_adjust_budget
from app.api.auth import create_session_response
from app.core.config import get_settings
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.service import micros_to_usd_str
from app.models import (
    Invitation,
    Organization,
    OrganizationMembership,
    ParticipantProfile,
    Program,
    User,
)
from app.security.deps import AuthContext, require_admin, require_admin_csrf
from app.security.passwords import hash_password, verify_password
from app.security.tokens import hash_session_token
from app.services.audit import record_audit_event
from app.services.email_service import send_transactional_email

router = APIRouter(tags=["Invitations"])

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _usd_to_micros(usd: float) -> int:
    return int((Decimal(str(usd)) * Decimal("1000000")).quantize(Decimal("1")))


class CreateInvitationRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    name: str = Field(default="", max_length=120)
    program_id: int
    budget_usd: float = Field(ge=0, le=1_000_000)
    expires_in_days: int = Field(default=7, ge=1, le=90)

    @field_validator("email")
    @classmethod
    def norm_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address.")
        return cleaned


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)


@router.get("/api/admin/invitations")
def list_invitations(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    now = utcnow()
    rows = db.scalars(
        select(Invitation)
        .where(Invitation.organization_id == auth.organization_id)
        .order_by(Invitation.created_at.desc())
        .limit(200)
    ).all()

    prog_ids = list({r.program_id for r in rows})
    progs = (
        {p.id: p.name for p in db.scalars(select(Program).where(Program.id.in_(prog_ids))).all()}
        if prog_ids
        else {}
    )

    items = []
    for inv in rows:
        effective_status = inv.status
        exp = ensure_utc(inv.expires_at) or now
        if effective_status == "pending" and exp <= now:
            effective_status = "expired"
        items.append(
            {
                "id": inv.id,
                "email": inv.email,
                "name": inv.name,
                "program_id": inv.program_id,
                "program_name": progs.get(inv.program_id, ""),
                "allocated_usd": micros_to_usd_str(inv.allocated_micros),
                "status": effective_status,
                "expires_at": exp.isoformat(),
                "accepted_at": inv.accepted_at.isoformat() if inv.accepted_at else None,
                "created_at": inv.created_at.isoformat(),
            }
        )
    return {"items": items}


@router.post("/api/admin/invitations", status_code=status.HTTP_201_CREATED)
def create_invitation(
    payload: CreateInvitationRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prog = db.get(Program, payload.program_id)
    if prog is None or prog.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="Program not found.")

    org = db.get(Organization, auth.organization_id)
    assert org is not None

    # Revoke any prior pending invitation for same email+program
    db.execute(
        update(Invitation)
        .where(
            Invitation.organization_id == org.id,
            Invitation.program_id == prog.id,
            Invitation.email == payload.email,
            Invitation.status == "pending",
        )
        .values(status="revoked")
    )

    raw_token = secrets.token_urlsafe(32)
    now = utcnow()
    expires_at = now + timedelta(days=payload.expires_in_days)
    alloc_micros = _usd_to_micros(payload.budget_usd)

    inv = Invitation(
        organization_id=org.id,
        program_id=prog.id,
        email=payload.email,
        name=payload.name.strip() or payload.email.split("@")[0],
        allocated_micros=alloc_micros,
        token_hash=hash_session_token(raw_token),
        status="pending",
        expires_at=expires_at,
        invited_by_user_id=auth.user.id,
    )
    db.add(inv)
    db.flush()

    settings = get_settings()
    invite_url = f"{settings.app_base_url}/accept-invitation?token={raw_token}"
    send_transactional_email(
        db,
        organization_id=org.id,
        to_email=inv.email,
        subject=f"You are invited to {org.name} on QuotaForge",
        body_text=(
            f"Hello {inv.name},\n\n"
            f"You have been invited to join '{prog.name}' at {org.name} "
            f"with ${micros_to_usd_str(alloc_micros)} in allocated credits.\n\n"
            f"Accept your invitation here:\n{invite_url}\n"
        ),
        action_url=invite_url,
        category="invitation",
    )
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="invitation.create",
        target_type="invitation",
        target_id=inv.id,
        metadata={"email": inv.email, "program_id": prog.id, "budget_usd": payload.budget_usd},
    )
    db.commit()
    db.refresh(inv)
    result = {
        "id": inv.id,
        "email": inv.email,
        "program_id": inv.program_id,
        "allocated_usd": micros_to_usd_str(inv.allocated_micros),
        "status": inv.status,
        "expires_at": inv.expires_at.isoformat(),
    }
    if settings.dev_inbox_allowed or org.is_demo or not settings.smtp_host:
        # Surface one-time copyable link in local/demo/no-SMTP setups (never logged)
        result["accept_url"] = invite_url
    return result


@router.post("/api/admin/invitations/{invitation_id}/resend")
def resend_invitation(
    invitation_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    inv = db.get(Invitation, invitation_id)
    if inv is None or inv.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    if inv.status == "accepted":
        raise HTTPException(status_code=400, detail="Invitation was already accepted.")
    if inv.status == "revoked":
        raise HTTPException(status_code=400, detail="Revoked invitations cannot be resent.")

    org = db.get(Organization, auth.organization_id)
    prog = db.get(Program, inv.program_id)
    assert org is not None and prog is not None

    raw_token = secrets.token_urlsafe(32)
    inv.token_hash = hash_session_token(raw_token)
    inv.expires_at = utcnow() + timedelta(days=7)
    inv.status = "pending"

    settings = get_settings()
    invite_url = f"{settings.app_base_url}/accept-invitation?token={raw_token}"
    send_transactional_email(
        db,
        organization_id=org.id,
        to_email=inv.email,
        subject=f"Reminder: Invitation to {org.name} on QuotaForge",
        body_text=f"Accept your invitation to '{prog.name}' here:\n{invite_url}\n",
        action_url=invite_url,
        category="invitation",
    )
    db.commit()
    return {"id": inv.id, "status": "pending", "expires_at": inv.expires_at.isoformat()}


@router.post("/api/admin/invitations/{invitation_id}/revoke")
def revoke_invitation(
    invitation_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    inv = db.get(Invitation, invitation_id)
    if inv is None or inv.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    if inv.status == "accepted":
        raise HTTPException(status_code=400, detail="Accepted invitations cannot be revoked.")
    inv.status = "revoked"
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="invitation.revoke",
        target_type="invitation",
        target_id=inv.id,
        metadata={"email": inv.email},
    )
    db.commit()
    return {"id": inv.id, "status": "revoked"}


@router.get("/api/invitations/preview")
def preview_invitation(
    token: str = Query(min_length=16, max_length=256),
    db: Session = Depends(get_db),
) -> dict:
    t_hash = hash_session_token(token.strip())
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == t_hash))
    now = utcnow()
    if inv is None or inv.status != "pending" or (ensure_utc(inv.expires_at) or now) <= now:
        raise HTTPException(status_code=400, detail="Invitation is invalid, expired, or already used.")

    org = db.get(Organization, inv.organization_id)
    prog = db.get(Program, inv.program_id)
    existing_user = db.scalar(select(User).where(User.email == inv.email))
    return {
        "email": inv.email,
        "name": inv.name,
        "organization_name": org.name if org else "",
        "program_name": prog.name if prog else "",
        "allocated_usd": micros_to_usd_str(inv.allocated_micros),
        "expires_at": (ensure_utc(inv.expires_at) or now).isoformat(),
        "existing_account": existing_user is not None,
    }


@router.post("/api/invitations/accept")
def accept_invitation(
    payload: AcceptInvitationRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    now = utcnow()
    t_hash = hash_session_token(payload.token.strip())

    # Atomically claim single-use pending invitation
    claim = db.execute(
        update(Invitation)
        .where(
            Invitation.token_hash == t_hash,
            Invitation.status == "pending",
            Invitation.expires_at > now,
        )
        .values(status="accepted", accepted_at=now)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invitation is invalid, expired, or already used.")

    inv = db.scalar(select(Invitation).where(Invitation.token_hash == t_hash))
    assert inv is not None
    prog = db.get(Program, inv.program_id)
    if prog is None:
        raise HTTPException(status_code=404, detail="Program not found.")

    user = db.scalar(select(User).where(User.email == inv.email))
    if user is None:
        if (
            len(payload.password) < 10
            or not any(c.islower() for c in payload.password)
            or not any(c.isupper() for c in payload.password)
            or not any(c.isdigit() for c in payload.password)
        ):
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail="Password must be >=10 characters with upper, lower, and digit.",
            )
        user = User(
            email=inv.email,
            name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role="participant",
            is_active=True,
            email_verified=True,
            email_verified_at=now,
        )
        db.add(user)
        db.flush()
    else:
        if not verify_password(payload.password, user.password_hash):
            db.rollback()
            raise HTTPException(
                status_code=401,
                detail="Incorrect password for existing account.",
            )

    existing_mem = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == inv.organization_id,
            OrganizationMembership.user_id == user.id,
        )
    )
    if existing_mem is None:
        db.add(
            OrganizationMembership(
                organization_id=inv.organization_id,
                user_id=user.id,
                role="participant",
                is_active=True,
            )
        )

    prof = db.scalar(
        select(ParticipantProfile).where(
            ParticipantProfile.user_id == user.id,
            ParticipantProfile.organization_id == inv.organization_id,
        )
    )
    if prof is None:
        org_obj = db.get(Organization, inv.organization_id)
        pool = "simulated" if (org_obj is None or org_obj.is_demo or org_obj.operating_mode == "simulated") else "live"
        prof = ParticipantProfile(
            user_id=user.id,
            organization_id=inv.organization_id,
            program_id=prog.id,
            status="active",
            expires_at=prog.ends_at,
        )
        db.add(prof)
        db.flush()
        allocate_or_adjust_budget(
            db,
            scope_type="participant",
            scope_id=prof.id,
            delta_micros=inv.allocated_micros,
            description=f"Invitation allocation for {inv.email}",
            actor_user_id=inv.invited_by_user_id,
            entry_type="allocation",
            pool=pool,
        )

    record_audit_event(
        db,
        organization_id=inv.organization_id,
        actor_user_id=user.id,
        actor_role="participant",
        action="invitation.accepted",
        target_type="invitation",
        target_id=inv.id,
        metadata={"email": inv.email, "program_id": prog.id},
    )
    db.commit()

    return create_session_response(
        db,
        user=user,
        request=request,
        response=response,
        login_method="invitation_accept",
        active_organization_id=inv.organization_id,
    )
