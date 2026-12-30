"""Participant self-service dashboard, API keys, usage, and playground endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.ledger import available_micros, get_or_create_budget_account
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.service import execute_gateway_chat, micros_to_usd_str
from app.models import ApiKey, GatewayRequest, ModelCatalog, OrganizationModelOverride, Program
from app.schemas.gateway import ChatCompletionRequest, ChatCompletionResponse
from app.security.deps import AuthContext, require_participant, require_participant_csrf
from app.security.tokens import generate_api_key
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/participant", tags=["Participant"])


class CreateParticipantKeyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class PlaygroundRequest(BaseModel):
    api_key: str = Field(min_length=10, max_length=200)
    model: str = Field(min_length=1, max_length=100)
    system_instruction: str = Field(default="", max_length=8000)
    user_message: str = Field(min_length=1, max_length=32000)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=256, ge=1, le=16384)


def _warning_level(allocated: int, used_plus_reserved: int) -> dict:
    if allocated <= 0:
        return {"percent": 100, "level": "exhausted", "message": "No credits allocated."}
    pct = int((used_plus_reserved * 100) / allocated)
    if pct >= 100:
        return {
            "percent": min(pct, 100),
            "level": "100",
            "message": "Budget exhausted (100%). Contact your organizer to request additional credits.",
        }
    if pct >= 95:
        return {
            "percent": pct,
            "level": "95",
            "message": "Critical budget warning (>=95% used). Reduce max_tokens or switch to a lighter model.",
        }
    if pct >= 80:
        return {
            "percent": pct,
            "level": "80",
            "message": "High budget usage (>=80% used). Monitor remaining credits carefully.",
        }
    if pct >= 50:
        return {
            "percent": pct,
            "level": "50",
            "message": "You have used over 50% of your allocated credits.",
        }
    return {"percent": pct, "level": "ok", "message": "Budget healthy."}


@router.get("/overview")
def participant_overview(
    auth: AuthContext = Depends(require_participant),
    db: Session = Depends(get_db),
) -> dict:
    participant = auth.participant
    assert participant is not None
    program = db.get(Program, participant.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Program not found.")

    org = auth.organization
    pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
    acct = get_or_create_budget_account(db, "participant", participant.id, pool=pool)
    avail = available_micros(acct)
    warning = _warning_level(acct.allocated_micros, acct.consumed_micros + acct.reserved_micros)

    now = utcnow()
    effective_expiry = ensure_utc(participant.expires_at) or ensure_utc(program.ends_at)
    seconds_remaining = max(0, int((effective_expiry - now).total_seconds())) if effective_expiry else None

    stats = db.execute(
        select(
            func.count(GatewayRequest.id),
            func.coalesce(func.sum(GatewayRequest.input_tokens), 0),
            func.coalesce(func.sum(GatewayRequest.output_tokens), 0),
        ).where(GatewayRequest.participant_id == participant.id)
    ).one()

    active_keys_count = db.scalar(
        select(func.count(ApiKey.id)).where(
            ApiKey.participant_id == participant.id,
            ApiKey.status == "active",
        )
    )

    # Usage over last 14 days for chart
    since = now - timedelta(days=14)
    rows = db.execute(
        select(GatewayRequest)
        .where(
            GatewayRequest.participant_id == participant.id,
            GatewayRequest.created_at >= since,
        )
        .order_by(GatewayRequest.created_at.asc())
    ).scalars().all()

    daily_map: dict[str, dict] = {}
    for r in rows:
        day = r.created_at.strftime("%Y-%m-%d")
        bucket = daily_map.setdefault(
            day, {"date": day, "requests": 0, "tokens": 0, "cost_micros": 0}
        )
        bucket["requests"] += 1
        bucket["tokens"] += (r.input_tokens or 0) + (r.output_tokens or 0)
        bucket["cost_micros"] += r.estimated_cost_micros or 0

    usage_series = [
        {
            **v,
            "cost_usd": float(micros_to_usd_str(v["cost_micros"]) or "0"),
        }
        for v in daily_map.values()
    ]

    recent_requests = db.scalars(
        select(GatewayRequest)
        .where(GatewayRequest.participant_id == participant.id)
        .order_by(GatewayRequest.created_at.desc())
        .limit(10)
    ).all()

    org = auth.organization
    org_is_sim = org is None or org.is_demo or org.operating_mode == "simulated"
    overrides = {
        o.model_id: o
        for o in db.scalars(
            select(OrganizationModelOverride).where(
                OrganizationModelOverride.organization_id == participant.organization_id
            )
        ).all()
    }
    allowed_models = []
    for mid in program.allowed_models_json or []:
        m = db.scalar(select(ModelCatalog).where(ModelCatalog.model_id == mid, ModelCatalog.is_enabled == True))  # noqa: E712
        if m is None:
            continue
        ov = overrides.get(m.model_id)
        if ov is not None and ov.is_enabled is False:
            continue
        if org_is_sim and m.provider != "demo":
            continue
        if not org_is_sim and m.provider == "demo":
            continue
        allowed_models.append(
            {
                "model_id": m.model_id,
                "display_name": m.display_name,
                "provider": m.provider,
                "is_simulated": m.provider == "demo",
            }
        )

    return {
        "participant": {
            "id": participant.id,
            "name": auth.user.name,
            "email": auth.user.email,
            "status": participant.status,
            "allow_self_key_rotation": participant.allow_self_key_rotation,
            "expires_at": effective_expiry.isoformat() if effective_expiry else None,
            "seconds_remaining": seconds_remaining,
        },
        "program": {
            "id": program.id,
            "name": program.name,
            "status": program.status,
            "starts_at": program.starts_at.isoformat(),
            "ends_at": program.ends_at.isoformat(),
            "max_output_tokens": program.max_output_tokens,
            "rpm_limit": program.rpm_limit,
            "tpm_limit": program.tpm_limit,
        },
        "budget": {
            "allocated_micros": acct.allocated_micros,
            "consumed_micros": acct.consumed_micros,
            "reserved_micros": acct.reserved_micros,
            "available_micros": avail,
            "allocated_usd": micros_to_usd_str(acct.allocated_micros),
            "consumed_usd": micros_to_usd_str(acct.consumed_micros),
            "reserved_usd": micros_to_usd_str(acct.reserved_micros),
            "available_usd": micros_to_usd_str(avail),
            "warning": warning,
        },
        "stats": {
            "total_requests": int(stats[0] or 0),
            "total_input_tokens": int(stats[1] or 0),
            "total_output_tokens": int(stats[2] or 0),
            "active_keys": int(active_keys_count or 0),
        },
        "allowed_models": allowed_models,
        "usage_over_time": usage_series,
        "recent_requests": [
            {
                "request_id": r.request_id,
                "model_id": r.model_id,
                "status": r.status,
                "http_status": r.http_status,
                "error_code": r.error_code,
                "error_message": r.error_message,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "estimated_cost_micros": r.estimated_cost_micros,
                "estimated_cost_usd": micros_to_usd_str(r.estimated_cost_micros),
                "latency_ms": r.latency_ms,
                "is_simulated": r.is_simulated,
                "accounting_state": r.accounting_state,
                "created_at": r.created_at.isoformat(),
            }
            for r in recent_requests
        ],
    }


@router.get("/api-keys")
def list_own_keys(
    auth: AuthContext = Depends(require_participant),
    db: Session = Depends(get_db),
) -> dict:
    participant = auth.participant
    assert participant is not None
    keys = db.scalars(
        select(ApiKey)
        .where(ApiKey.participant_id == participant.id)
        .order_by(ApiKey.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": k.id,
                "name": k.name,
                "masked_key": k.masked_key,
                "status": k.status,
                "allowed_models": k.allowed_models_json,
                "rpm_limit": k.rpm_limit,
                "expires_at": k.expires_at.isoformat() if k.expires_at else None,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                "created_at": k.created_at.isoformat(),
                "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
            }
            for k in keys
        ]
    }


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def create_own_key(
    payload: CreateParticipantKeyRequest,
    auth: AuthContext = Depends(require_participant_csrf),
    db: Session = Depends(get_db),
) -> dict:
    participant = auth.participant
    assert participant is not None
    if participant.status != "active":
        raise HTTPException(status_code=403, detail="Participant account is not active.")
    if not participant.allow_self_key_rotation:
        raise HTTPException(
            status_code=403,
            detail="Self-service key generation is disabled for your account.",
        )

    active_count = db.scalar(
        select(func.count(ApiKey.id)).where(
            ApiKey.participant_id == participant.id, ApiKey.status == "active"
        )
    )
    if (active_count or 0) >= 5:
        raise HTTPException(
            status_code=400,
            detail="Maximum of 5 active API keys per participant. Revoke an existing key first.",
        )

    org = auth.organization
    key_mode = "live" if (org and not org.is_demo and org.operating_mode == "live") else "demo"
    gen = generate_api_key(key_mode)
    expires_at = (
        utcnow() + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days
        else participant.expires_at
    )
    key = ApiKey(
        participant_id=participant.id,
        program_id=participant.program_id,
        name=payload.name.strip(),
        key_prefix=gen.prefix,
        masked_key=gen.masked,
        key_hash=gen.key_hash,
        status="active",
        expires_at=expires_at,
    )
    db.add(key)
    db.flush()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="participant",
        action="api_key.create_self",
        target_type="api_key",
        target_id=key.id,
        metadata={"masked_key": key.masked_key, "name": key.name},
    )
    db.commit()
    db.refresh(key)
    return {
        "id": key.id,
        "name": key.name,
        "masked_key": key.masked_key,
        "plaintext_key": gen.plaintext,  # Displayed ONCE
        "status": key.status,
        "expires_at": key.expires_at.isoformat() if key.expires_at else None,
        "created_at": key.created_at.isoformat(),
    }


@router.post("/api-keys/{key_id}/rotate")
def rotate_own_key(
    key_id: int,
    auth: AuthContext = Depends(require_participant_csrf),
    db: Session = Depends(get_db),
) -> dict:
    participant = auth.participant
    assert participant is not None
    if not participant.allow_self_key_rotation:
        raise HTTPException(status_code=403, detail="Key rotation is disabled for your account.")

    old_key = db.get(ApiKey, key_id)
    if old_key is None or old_key.participant_id != participant.id:
        raise HTTPException(status_code=404, detail="API key not found.")
    if old_key.status != "active":
        raise HTTPException(status_code=400, detail="Only active keys can be rotated.")

    now = utcnow()
    old_key.status = "revoked"
    old_key.revoked_at = now

    org = auth.organization
    key_mode = "live" if (org and not org.is_demo and org.operating_mode == "live") else "demo"
    gen = generate_api_key(key_mode)
    new_key = ApiKey(
        participant_id=participant.id,
        program_id=participant.program_id,
        name=old_key.name,
        key_prefix=gen.prefix,
        masked_key=gen.masked,
        key_hash=gen.key_hash,
        status="active",
        allowed_models_json=old_key.allowed_models_json,
        rpm_limit=old_key.rpm_limit,
        expires_at=old_key.expires_at,
    )
    db.add(new_key)
    db.flush()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="participant",
        action="api_key.rotate_self",
        target_type="api_key",
        target_id=new_key.id,
        metadata={"replaced_key_id": old_key.id, "new_masked_key": new_key.masked_key},
    )
    db.commit()
    db.refresh(new_key)
    return {
        "id": new_key.id,
        "name": new_key.name,
        "masked_key": new_key.masked_key,
        "plaintext_key": gen.plaintext,
        "status": new_key.status,
        "created_at": new_key.created_at.isoformat(),
    }


@router.post("/api-keys/{key_id}/revoke")
def revoke_own_key(
    key_id: int,
    auth: AuthContext = Depends(require_participant_csrf),
    db: Session = Depends(get_db),
) -> dict:
    participant = auth.participant
    assert participant is not None
    key = db.get(ApiKey, key_id)
    if key is None or key.participant_id != participant.id:
        raise HTTPException(status_code=404, detail="API key not found.")
    if key.status == "revoked":
        return {"id": key.id, "status": "revoked"}

    key.status = "revoked"
    key.revoked_at = utcnow()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="participant",
        action="api_key.revoke_self",
        target_type="api_key",
        target_id=key.id,
        metadata={"masked_key": key.masked_key},
    )
    db.commit()
    return {"id": key.id, "status": "revoked"}


@router.get("/requests")
def list_own_requests(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(require_participant),
    db: Session = Depends(get_db),
) -> dict:
    participant = auth.participant
    assert participant is not None
    total = db.scalar(
        select(func.count(GatewayRequest.id)).where(
            GatewayRequest.participant_id == participant.id
        )
    )
    rows = db.scalars(
        select(GatewayRequest)
        .where(GatewayRequest.participant_id == participant.id)
        .order_by(GatewayRequest.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "request_id": r.request_id,
                "model_id": r.model_id,
                "provider": r.provider,
                "status": r.status,
                "http_status": r.http_status,
                "error_code": r.error_code,
                "error_message": r.error_message,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "total_tokens": r.total_tokens,
                "estimated_cost_micros": r.estimated_cost_micros,
                "estimated_cost_usd": micros_to_usd_str(r.estimated_cost_micros),
                "latency_ms": r.latency_ms,
                "is_simulated": r.is_simulated,
                "accounting_state": r.accounting_state,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.post("/playground", response_model=ChatCompletionResponse)
async def execute_playground(
    payload: PlaygroundRequest,
    auth: AuthContext = Depends(require_participant_csrf),
    db: Session = Depends(get_db),
) -> ChatCompletionResponse:
    """Execute a playground request through the exact same gateway pipeline."""
    messages = []
    if payload.system_instruction.strip():
        messages.append({"role": "system", "content": payload.system_instruction.strip()})
    messages.append({"role": "user", "content": payload.user_message.strip()})

    gw_req = ChatCompletionRequest(
        model=payload.model,
        messages=messages,  # type: ignore[arg-type]
        max_tokens=payload.max_tokens,
        temperature=payload.temperature,
        stream=False,
    )
    return await execute_gateway_chat(
        db,
        raw_api_key=payload.api_key.strip(),
        payload=gw_req,
    )
