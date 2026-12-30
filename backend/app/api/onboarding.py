"""Guided first-time organization onboarding and encrypted provider credential endpoints."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.database.session import get_db
from app.models import (
    GatewayRequest,
    Invitation,
    Organization,
    ParticipantProfile,
    Program,
    ProviderCredential,
)
from app.security.deps import AuthContext, require_admin, require_admin_csrf
from app.security.encryption import (
    decrypt_provider_secret,
    encrypt_provider_secret,
    mask_provider_secret,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/admin/onboarding", tags=["Onboarding"])


class OnboardingProfileRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=120)
    intended_use: str = Field(min_length=2, max_length=160)
    expected_participants: int = Field(ge=1, le=100000)
    timezone: str = Field(min_length=2, max_length=64)


class OnboardingModeRequest(BaseModel):
    operating_mode: str = Field(pattern="^(simulated|live)$")


class ProviderCredentialRequest(BaseModel):
    provider: str = Field(default="gemini", pattern="^gemini$")
    api_key: str = Field(min_length=10, max_length=256)


@router.get("")
def get_onboarding_status(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    org_id = auth.organization_id
    assert org_id is not None
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")

    cred = db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == org_id,
            ProviderCredential.provider == "gemini",
        )
    )
    prog_count = int(
        db.scalar(select(func.count(Program.id)).where(Program.organization_id == org_id)) or 0
    )
    part_count = int(
        db.scalar(
            select(func.count(ParticipantProfile.id)).where(
                ParticipantProfile.organization_id == org_id
            )
        )
        or 0
    )
    inv_count = int(
        db.scalar(select(func.count(Invitation.id)).where(Invitation.organization_id == org_id)) or 0
    )
    req_count = int(
        db.scalar(
            select(func.count(GatewayRequest.id)).where(GatewayRequest.organization_id == org_id)
        )
        or 0
    )

    provider_ready = org.operating_mode == "simulated" or cred is not None
    checklist = {
        "org_profile_done": bool(org.intended_use),
        "mode_selected": org.operating_mode in ("simulated", "live"),
        "provider_ready": provider_ready,
        "program_created": prog_count > 0,
        "participant_invited": (part_count + inv_count) > 0,
        "first_request_done": req_count > 0,
    }

    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "is_demo": org.is_demo,
            "intended_use": org.intended_use,
            "expected_participants": org.expected_participants,
            "timezone": org.timezone,
            "operating_mode": org.operating_mode,
            "onboarding_step": org.onboarding_step,
            "onboarding_completed": org.onboarding_completed_at is not None,
        },
        "provider_credential": {
            "configured": cred is not None,
            "provider": cred.provider if cred else "gemini",
            "masked_key": cred.masked_key if cred else None,
            "is_verified": cred.is_verified if cred else False,
            "verified_at": cred.verified_at.isoformat() if cred and cred.verified_at else None,
        },
        "checklist": checklist,
    }


@router.post("/profile")
def save_onboarding_profile(
    payload: OnboardingProfileRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, auth.organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")

    org.name = payload.organization_name.strip()
    org.intended_use = payload.intended_use.strip()
    org.expected_participants = payload.expected_participants
    org.timezone = payload.timezone.strip()
    org.onboarding_step = max(org.onboarding_step, 2)
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=auth.user.id,
        actor_role="owner",
        action="onboarding.profile_saved",
        target_type="organization",
        target_id=org.id,
    )
    db.commit()
    return {"status": "saved", "onboarding_step": org.onboarding_step}


@router.post("/mode")
def save_onboarding_mode(
    payload: OnboardingModeRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, auth.organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    if org.is_demo and payload.operating_mode == "live":
        raise HTTPException(status_code=403, detail="Demo organizations cannot switch to live mode.")

    org.operating_mode = payload.operating_mode
    org.onboarding_step = max(org.onboarding_step, 3)
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=auth.user.id,
        actor_role="owner",
        action="onboarding.mode_saved",
        target_type="organization",
        target_id=org.id,
        metadata={"operating_mode": payload.operating_mode},
    )
    db.commit()
    return {"status": "saved", "operating_mode": org.operating_mode}


@router.post("/provider")
def save_provider_credential(
    payload: ProviderCredentialRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, auth.organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    if org.is_demo:
        raise HTTPException(status_code=403, detail="Demo organizations cannot store live provider keys.")

    encrypted = encrypt_provider_secret(payload.api_key.strip())
    masked = mask_provider_secret(payload.api_key.strip())
    cred = db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == org.id,
            ProviderCredential.provider == payload.provider,
        )
    )
    if cred is None:
        cred = ProviderCredential(
            organization_id=org.id,
            provider=payload.provider,
            encrypted_api_key=encrypted,
            masked_key=masked,
            is_verified=False,
            created_by_user_id=auth.user.id,
        )
        db.add(cred)
    else:
        cred.encrypted_api_key = encrypted
        cred.masked_key = masked
        cred.is_verified = False
        cred.verified_at = None

    org.operating_mode = "live"
    org.onboarding_step = max(org.onboarding_step, 4)
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=auth.user.id,
        actor_role="owner",
        action="provider.credential_saved",
        target_type="provider_credential",
        target_id=payload.provider,
        metadata={"masked_key": masked},
    )
    db.commit()
    return {"configured": True, "masked_key": masked, "is_verified": False}


@router.post("/provider/verify")
async def verify_provider_credential(
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    """Verify the organization's encrypted Gemini credential via non-billable models list endpoint."""
    cred = db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == auth.organization_id,
            ProviderCredential.provider == "gemini",
        )
    )
    if cred is None:
        raise HTTPException(status_code=404, detail="No Gemini credential configured for this organization.")

    settings = get_settings()
    raw_key = decrypt_provider_secret(cred.encrypted_api_key)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{settings.gemini_api_base_url}/v1beta/models",
                headers={"x-goog-api-key": raw_key},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Could not reach Gemini API endpoint.") from exc

    if resp.status_code != 200:
        cred.is_verified = False
        cred.verified_at = None
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Provider rejected the API key (HTTP {resp.status_code}).",
        )

    cred.is_verified = True
    cred.verified_at = utcnow()
    db.commit()
    return {"is_verified": True, "masked_key": cred.masked_key}


@router.delete("/provider")
def delete_provider_credential(
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    cred = db.scalar(
        select(ProviderCredential).where(
            ProviderCredential.organization_id == auth.organization_id,
            ProviderCredential.provider == "gemini",
        )
    )
    if cred is not None:
        db.delete(cred)
    org = db.get(Organization, auth.organization_id)
    if org is not None:
        org.operating_mode = "simulated"
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="owner",
        action="provider.credential_removed",
        target_type="provider_credential",
        target_id="gemini",
    )
    db.commit()
    return {"configured": False, "operating_mode": "simulated"}


@router.post("/complete")
def complete_onboarding(
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, auth.organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")

    prog_count = int(
        db.scalar(select(func.count(Program.id)).where(Program.organization_id == org.id)) or 0
    )
    if prog_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Create at least one program before marking onboarding complete.",
        )

    if org.operating_mode == "live":
        cred = db.scalar(
            select(ProviderCredential).where(
                ProviderCredential.organization_id == org.id,
                ProviderCredential.provider == "gemini",
            )
        )
        if cred is None:
            raise HTTPException(
                status_code=400,
                detail="Configure a Gemini provider key or switch to Simulated mode first.",
            )

    org.onboarding_step = 6
    org.onboarding_completed_at = utcnow()
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=auth.user.id,
        actor_role="owner",
        action="onboarding.completed",
        target_type="organization",
        target_id=org.id,
    )
    db.commit()
    return {"onboarding_completed": True}
