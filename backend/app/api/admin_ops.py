"""Admin API Keys, Models/Pricing, Request Logs, Unresolved Accounting, Audit Logs, and Settings."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.accounting.ledger import (
    allocate_or_adjust_budget,
    available_micros,
    get_or_create_budget_account,
    resolve_unresolved_reservation,
)
from app.core.config import get_settings
from app.core.time import utcnow
from app.database.session import get_db
from app.gateway.service import micros_to_usd_str
from app.models import (
    AccountingLedgerEntry,
    ApiKey,
    AuditEvent,
    BudgetReservation,
    GatewayRequest,
    ModelCatalog,
    ModelPricingVersion,
    Organization,
    OrganizationModelOverride,
    ParticipantProfile,
    Program,
    User,
)
from app.security.deps import AuthContext, require_admin, require_admin_csrf
from app.security.tokens import generate_api_key
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/admin", tags=["Admin Operations"])


class AdminCreateKeyRequest(BaseModel):
    participant_id: int
    name: str = Field(min_length=2, max_length=120)
    allowed_models: list[str] | None = None
    rpm_limit: int | None = Field(default=None, ge=1, le=5000)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class UpdateModelRequest(BaseModel):
    is_enabled: bool | None = None
    display_name: str | None = Field(default=None, min_length=2, max_length=140)


class CreatePricingVersionRequest(BaseModel):
    input_cost_per_million_usd: float = Field(ge=0, le=1000)
    output_cost_per_million_usd: float = Field(ge=0, le=1000)
    cached_input_cost_per_million_usd: float = Field(default=0.0, ge=0, le=1000)
    reasoning_cost_per_million_usd: float = Field(default=0.0, ge=0, le=1000)
    pricing_source: str = Field(min_length=2, max_length=255)
    is_verified: bool = False


class ResolveUnresolvedRequest(BaseModel):
    action: str = Field(pattern="^(settle|release)$")
    settled_usd: float = Field(default=0.0, ge=0, le=1000)
    note: str = Field(min_length=2, max_length=255)


class AdjustOrgBudgetRequest(BaseModel):
    delta_usd: float = Field(ge=-10_000_000, le=10_000_000)
    reason: str = Field(min_length=2, max_length=255)


def _usd_to_micros(usd: float) -> int:
    return int((Decimal(str(usd)) * Decimal("1000000")).quantize(Decimal("1")))


# ---------------- API KEYS ----------------


@router.get("/api-keys")
def list_admin_api_keys(
    search: str | None = Query(default=None),
    participant_id: int | None = Query(default=None),
    program_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    stmt = (
        select(ApiKey)
        .join(Program, Program.id == ApiKey.program_id)
        .where(Program.organization_id == auth.organization_id)
    )
    if participant_id is not None:
        stmt = stmt.where(ApiKey.participant_id == participant_id)
    if program_id is not None:
        stmt = stmt.where(ApiKey.program_id == program_id)
    if status_filter:
        stmt = stmt.where(ApiKey.status == status_filter)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(ApiKey.name.ilike(like), ApiKey.masked_key.ilike(like)))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    keys = db.scalars(
        stmt.order_by(ApiKey.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    p_ids = list({k.participant_id for k in keys})
    prog_ids = list({k.program_id for k in keys})
    p_names: dict[int, str] = {}
    if p_ids:
        rows = db.execute(
            select(ParticipantProfile.id, User.name)
            .join(User, User.id == ParticipantProfile.user_id)
            .where(ParticipantProfile.id.in_(p_ids))
        ).all()
        p_names = {pid: name for pid, name in rows}
    prog_names: dict[int, str] = {}
    if prog_ids:
        for pr in db.scalars(select(Program).where(Program.id.in_(prog_ids))).all():
            prog_names[pr.id] = pr.name

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": k.id,
                "participant_id": k.participant_id,
                "participant_name": p_names.get(k.participant_id, ""),
                "program_id": k.program_id,
                "program_name": prog_names.get(k.program_id, ""),
                "name": k.name,
                "masked_key": k.masked_key,
                "status": k.status,
                "allowed_models": k.allowed_models_json,
                "rpm_limit": k.rpm_limit,
                "expires_at": k.expires_at.isoformat() if k.expires_at else None,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
                "created_at": k.created_at.isoformat(),
            }
            for k in keys
        ]
    }


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def admin_create_api_key(
    payload: AdminCreateKeyRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prof = db.get(ParticipantProfile, payload.participant_id)
    if prof is None or prof.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="Participant not found.")

    org = auth.organization
    key_mode = "live" if (org and not org.is_demo and org.operating_mode == "live") else "demo"
    gen = generate_api_key(key_mode)
    expires_at = (
        utcnow() + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days
        else prof.expires_at
    )
    key = ApiKey(
        participant_id=prof.id,
        program_id=prof.program_id,
        name=payload.name.strip(),
        key_prefix=gen.prefix,
        masked_key=gen.masked,
        key_hash=gen.key_hash,
        status="active",
        allowed_models_json=payload.allowed_models,
        rpm_limit=payload.rpm_limit,
        expires_at=expires_at,
    )
    db.add(key)
    db.flush()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="api_key.create_admin",
        target_type="api_key",
        target_id=key.id,
        metadata={"participant_id": prof.id, "masked_key": key.masked_key},
    )
    db.commit()
    db.refresh(key)
    return {
        "id": key.id,
        "participant_id": key.participant_id,
        "name": key.name,
        "masked_key": key.masked_key,
        "plaintext_key": gen.plaintext,  # Displayed ONCE
        "status": key.status,
        "created_at": key.created_at.isoformat(),
    }


@router.post("/api-keys/{key_id}/revoke")
def admin_revoke_api_key(
    key_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    key = db.get(ApiKey, key_id)
    prog = db.get(Program, key.program_id) if key else None
    if key is None or prog is None or prog.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="API key not found.")
    key.status = "revoked"
    key.revoked_at = utcnow()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="api_key.revoke_admin",
        target_type="api_key",
        target_id=key.id,
        metadata={"masked_key": key.masked_key, "participant_id": key.participant_id},
    )
    db.commit()
    return {"id": key.id, "status": "revoked"}


@router.post("/api-keys/{key_id}/rotate")
def admin_rotate_api_key(
    key_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    old_key = db.get(ApiKey, key_id)
    prog = db.get(Program, old_key.program_id) if old_key else None
    if old_key is None or prog is None or prog.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="API key not found.")
    if old_key.status != "active":
        raise HTTPException(status_code=400, detail="Only active keys can be rotated.")

    old_key.status = "revoked"
    old_key.revoked_at = utcnow()

    org = auth.organization
    key_mode = "live" if (org and not org.is_demo and org.operating_mode == "live") else "demo"
    gen = generate_api_key(key_mode)
    new_key = ApiKey(
        participant_id=old_key.participant_id,
        program_id=old_key.program_id,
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
        actor_role="admin",
        action="api_key.rotate_admin",
        target_type="api_key",
        target_id=new_key.id,
        metadata={"replaced_key_id": old_key.id, "new_masked_key": new_key.masked_key},
    )
    db.commit()
    return {
        "id": new_key.id,
        "masked_key": new_key.masked_key,
        "plaintext_key": gen.plaintext,
        "status": new_key.status,
    }


# ---------------- MODELS & PRICING ----------------


class OrgModelOverrideRequest(BaseModel):
    is_enabled: bool | None = None
    input_cost_per_million_usd: float | None = Field(default=None, ge=0, le=1000)
    output_cost_per_million_usd: float | None = Field(default=None, ge=0, le=1000)
    cached_input_cost_per_million_usd: float | None = Field(default=None, ge=0, le=1000)
    reasoning_cost_per_million_usd: float | None = Field(default=None, ge=0, le=1000)
    pricing_source: str | None = Field(default=None, max_length=255)
    is_verified: bool | None = None


@router.get("/models")
def list_models_and_pricing(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    models = db.scalars(
        select(ModelCatalog).order_by(ModelCatalog.provider.asc(), ModelCatalog.model_id.asc())
    ).all()
    overrides = {
        o.model_id: o
        for o in db.scalars(
            select(OrganizationModelOverride).where(
                OrganizationModelOverride.organization_id == auth.organization_id
            )
        ).all()
    }
    items = []
    for m in models:
        versions = db.scalars(
            select(ModelPricingVersion)
            .where(ModelPricingVersion.model_id == m.model_id)
            .order_by(ModelPricingVersion.version.desc())
        ).all()
        active = next((v for v in versions if v.is_active), None)
        ov = overrides.get(m.model_id)
        effective_enabled = m.is_enabled if (ov is None or ov.is_enabled is None) else (m.is_enabled and ov.is_enabled)
        has_price_override = ov is not None and (
            ov.input_cost_per_million_micros is not None
            or ov.output_cost_per_million_micros is not None
        )
        items.append(
            {
                "id": m.id,
                "model_id": m.model_id,
                "display_name": m.display_name,
                "provider": m.provider,
                "description": m.description,
                "is_enabled": effective_enabled,
                "global_is_enabled": m.is_enabled,
                "org_enabled_override": ov.is_enabled if ov else None,
                "has_org_pricing_override": has_price_override,
                "can_manage_global": bool(auth.user.is_platform_admin),
                "is_demo_only": m.is_demo_only,
                "max_context_tokens": m.max_context_tokens,
                "supports_reasoning_tokens": m.supports_reasoning_tokens,
                "active_pricing": {
                    "id": active.id if active else None,
                    "version": active.version if active else 0,
                    "input_cost_per_million_usd": micros_to_usd_str(
                        ov.input_cost_per_million_micros
                        if (ov and ov.input_cost_per_million_micros is not None)
                        else (active.input_cost_per_million_micros if active else 0)
                    ),
                    "output_cost_per_million_usd": micros_to_usd_str(
                        ov.output_cost_per_million_micros
                        if (ov and ov.output_cost_per_million_micros is not None)
                        else (active.output_cost_per_million_micros if active else 0)
                    ),
                    "cached_input_cost_per_million_usd": micros_to_usd_str(
                        ov.cached_input_cost_per_million_micros
                        if (ov and ov.cached_input_cost_per_million_micros is not None)
                        else (active.cached_input_cost_per_million_micros if active else 0)
                    ),
                    "reasoning_cost_per_million_usd": micros_to_usd_str(
                        ov.reasoning_cost_per_million_micros
                        if (ov and ov.reasoning_cost_per_million_micros is not None)
                        else (active.reasoning_cost_per_million_micros if active else 0)
                    ),
                    "pricing_source": (
                        ov.pricing_source
                        if (ov and ov.pricing_source)
                        else (active.pricing_source if active else "")
                    ),
                    "is_verified": (
                        ov.is_verified
                        if (ov and ov.is_verified is not None)
                        else (active.is_verified if active else False)
                    ),
                    "effective_from": active.effective_from.isoformat() if active else None,
                    "scope": "organization" if has_price_override else "platform",
                }
                if (active or has_price_override)
                else None,
                "version_count": len(versions),
            }
        )
    return {"items": items, "can_manage_global": bool(auth.user.is_platform_admin)}


@router.patch("/org-models/{model_id}")
def update_org_model_override(
    model_id: str,
    payload: OrgModelOverrideRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    """Update organization-scoped model enablement or pricing override without mutating global catalog."""
    model = db.scalar(select(ModelCatalog).where(ModelCatalog.model_id == model_id))
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found.")

    ov = db.scalar(
        select(OrganizationModelOverride).where(
            OrganizationModelOverride.organization_id == auth.organization_id,
            OrganizationModelOverride.model_id == model_id,
        )
    )
    if ov is None:
        ov = OrganizationModelOverride(
            organization_id=auth.organization_id,
            model_id=model_id,
        )
        db.add(ov)

    if payload.is_enabled is not None:
        ov.is_enabled = payload.is_enabled
    if payload.input_cost_per_million_usd is not None:
        ov.input_cost_per_million_micros = _usd_to_micros(payload.input_cost_per_million_usd)
    if payload.output_cost_per_million_usd is not None:
        ov.output_cost_per_million_micros = _usd_to_micros(payload.output_cost_per_million_usd)
    if payload.cached_input_cost_per_million_usd is not None:
        ov.cached_input_cost_per_million_micros = _usd_to_micros(
            payload.cached_input_cost_per_million_usd
        )
    if payload.reasoning_cost_per_million_usd is not None:
        ov.reasoning_cost_per_million_micros = _usd_to_micros(
            payload.reasoning_cost_per_million_usd
        )
    if payload.pricing_source is not None:
        ov.pricing_source = payload.pricing_source.strip()
    if payload.is_verified is not None:
        ov.is_verified = payload.is_verified

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="org_model.override",
        target_type="model",
        target_id=model.model_id,
        metadata={
            "is_enabled": ov.is_enabled,
            "has_pricing_override": ov.input_cost_per_million_micros is not None,
        },
    )
    db.commit()
    return {
        "model_id": model.model_id,
        "organization_id": auth.organization_id,
        "is_enabled": m_eff
        if (m_eff := (model.is_enabled if ov.is_enabled is None else (model.is_enabled and ov.is_enabled)))
        else False,
        "org_enabled_override": ov.is_enabled,
    }


@router.patch("/models/{model_id}")
def update_model(
    model_id: str,
    payload: UpdateModelRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    if not auth.user.is_platform_admin:
        raise HTTPException(
            status_code=403,
            detail="Platform administrator privileges are required to modify the global model catalog. "
            "Use /api/admin/org-models/{model_id} for organization-scoped settings.",
        )
    model = db.scalar(select(ModelCatalog).where(ModelCatalog.model_id == model_id))
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found.")
    if payload.is_enabled is not None:
        model.is_enabled = payload.is_enabled
    if payload.display_name is not None:
        model.display_name = payload.display_name.strip()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="platform_admin",
        action="model.update_global",
        target_type="model",
        target_id=model.model_id,
        metadata={"is_enabled": model.is_enabled},
    )
    db.commit()
    return {"model_id": model.model_id, "is_enabled": model.is_enabled, "display_name": model.display_name}


@router.post("/models/{model_id}/pricing", status_code=status.HTTP_201_CREATED)
def create_model_pricing_version(
    model_id: str,
    payload: CreatePricingVersionRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    if not auth.user.is_platform_admin:
        raise HTTPException(
            status_code=403,
            detail="Platform administrator privileges are required to modify global pricing versions. "
            "Use /api/admin/org-models/{model_id} for organization-scoped pricing overrides.",
        )
    model = db.scalar(select(ModelCatalog).where(ModelCatalog.model_id == model_id))
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found.")

    prev_versions = db.scalars(
        select(ModelPricingVersion).where(ModelPricingVersion.model_id == model_id)
    ).all()
    next_ver = max((v.version for v in prev_versions), default=0) + 1
    for v in prev_versions:
        v.is_active = False

    new_ver = ModelPricingVersion(
        model_id=model.model_id,
        version=next_ver,
        provider=model.provider,
        input_cost_per_million_micros=_usd_to_micros(payload.input_cost_per_million_usd),
        output_cost_per_million_micros=_usd_to_micros(payload.output_cost_per_million_usd),
        cached_input_cost_per_million_micros=_usd_to_micros(payload.cached_input_cost_per_million_usd),
        reasoning_cost_per_million_micros=_usd_to_micros(payload.reasoning_cost_per_million_usd),
        pricing_source=payload.pricing_source.strip(),
        is_verified=payload.is_verified,
        is_active=True,
    )
    db.add(new_ver)
    db.flush()
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="platform_admin",
        action="pricing.create_version_global",
        target_type="model",
        target_id=model.model_id,
        metadata={"version": next_ver, "is_verified": payload.is_verified},
    )
    db.commit()
    return {"id": new_ver.id, "model_id": model.model_id, "version": new_ver.version}


# ---------------- REQUEST LOGS & UNRESOLVED ACCOUNTING ----------------


@router.get("/requests")
def list_admin_requests(
    search: str | None = Query(default=None),
    program_id: int | None = Query(default=None),
    model_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    accounting_state: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(GatewayRequest).where(GatewayRequest.organization_id == auth.organization_id)
    count_stmt = select(func.count(GatewayRequest.id)).where(
        GatewayRequest.organization_id == auth.organization_id
    )

    if search and search.strip():
        like = f"%{search.strip()}%"
        cond = or_(GatewayRequest.request_id.ilike(like), GatewayRequest.model_id.ilike(like))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if program_id is not None:
        stmt = stmt.where(GatewayRequest.program_id == program_id)
        count_stmt = count_stmt.where(GatewayRequest.program_id == program_id)
    if model_id:
        stmt = stmt.where(GatewayRequest.model_id == model_id)
        count_stmt = count_stmt.where(GatewayRequest.model_id == model_id)
    if status_filter:
        stmt = stmt.where(GatewayRequest.status == status_filter)
        count_stmt = count_stmt.where(GatewayRequest.status == status_filter)
    if accounting_state:
        stmt = stmt.where(GatewayRequest.accounting_state == accounting_state)
        count_stmt = count_stmt.where(GatewayRequest.accounting_state == accounting_state)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(GatewayRequest.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    p_ids = list({r.participant_id for r in rows})
    prog_ids = list({r.program_id for r in rows})
    key_ids = list({r.api_key_id for r in rows if r.api_key_id is not None})

    p_names: dict[int, str] = {}
    if p_ids:
        for pid, uname in db.execute(
            select(ParticipantProfile.id, User.name)
            .join(User, User.id == ParticipantProfile.user_id)
            .where(ParticipantProfile.id.in_(p_ids))
        ).all():
            p_names[pid] = uname

    prog_names = (
        {p.id: p.name for p in db.scalars(select(Program).where(Program.id.in_(prog_ids))).all()}
        if prog_ids
        else {}
    )
    key_masks = (
        {k.id: k.masked_key for k in db.scalars(select(ApiKey).where(ApiKey.id.in_(key_ids))).all()}
        if key_ids
        else {}
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "request_id": r.request_id,
                "participant_id": r.participant_id,
                "participant_name": p_names.get(r.participant_id, ""),
                "program_id": r.program_id,
                "program_name": prog_names.get(r.program_id, ""),
                "masked_key": key_masks.get(r.api_key_id or -1, "N/A"),
                "provider": r.provider,
                "model_id": r.model_id,
                "status": r.status,
                "http_status": r.http_status,
                "error_code": r.error_code,
                "error_message": r.error_message,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "total_tokens": r.total_tokens,
                "estimated_cost_micros": r.estimated_cost_micros,
                "estimated_cost_usd": micros_to_usd_str(r.estimated_cost_micros),
                "reserved_cost_micros": r.reserved_cost_micros,
                "latency_ms": r.latency_ms,
                "is_simulated": r.is_simulated,
                "accounting_state": r.accounting_state,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/requests/{request_id}")
def get_request_detail(
    request_id: str,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    req = db.scalar(
        select(GatewayRequest).where(
            GatewayRequest.request_id == request_id,
            GatewayRequest.organization_id == auth.organization_id,
        )
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    ledger = db.scalars(
        select(AccountingLedgerEntry)
        .where(AccountingLedgerEntry.request_id == request_id)
        .order_by(AccountingLedgerEntry.id.asc())
    ).all()
    return {
        "request_id": req.request_id,
        "provider": req.provider,
        "model_id": req.model_id,
        "status": req.status,
        "http_status": req.http_status,
        "error_code": req.error_code,
        "error_message": req.error_message,
        "input_tokens": req.input_tokens,
        "output_tokens": req.output_tokens,
        "cached_tokens": req.cached_tokens,
        "reasoning_tokens": req.reasoning_tokens,
        "total_tokens": req.total_tokens,
        "estimated_cost_usd": micros_to_usd_str(req.estimated_cost_micros),
        "reserved_cost_usd": micros_to_usd_str(req.reserved_cost_micros),
        "latency_ms": req.latency_ms,
        "is_simulated": req.is_simulated,
        "accounting_state": req.accounting_state,
        "usage_metadata_available": req.usage_metadata_available,
        "created_at": req.created_at.isoformat(),
        "ledger_entries": [
            {
                "id": e.id,
                "entry_type": e.entry_type,
                "scope_type": e.scope_type,
                "scope_id": e.scope_id,
                "amount_micros": e.amount_micros,
                "balance_after_micros": e.balance_after_micros,
                "description": e.description,
                "created_at": e.created_at.isoformat(),
            }
            for e in ledger
        ],
    }


@router.get("/accounting/unresolved")
def list_unresolved_accounting(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.scalars(
        select(BudgetReservation)
        .where(
            BudgetReservation.organization_id == auth.organization_id,
            BudgetReservation.status == "unresolved",
        )
        .order_by(BudgetReservation.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "request_id": r.request_id,
                "participant_id": r.participant_id,
                "program_id": r.program_id,
                "reserved_micros": r.reserved_micros,
                "reserved_usd": micros_to_usd_str(r.reserved_micros),
                "status": r.status,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/accounting/unresolved/{request_id}/resolve")
def resolve_unresolved_entry(
    request_id: str,
    payload: ResolveUnresolvedRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    existing_res = db.scalar(
        select(BudgetReservation).where(
            BudgetReservation.request_id == request_id,
            BudgetReservation.organization_id == auth.organization_id,
        )
    )
    if existing_res is None:
        raise HTTPException(status_code=404, detail="Unresolved reservation not found.")
    try:
        res = resolve_unresolved_reservation(
            db,
            request_id=request_id,
            action=payload.action,
            settled_micros=_usd_to_micros(payload.settled_usd),
            actor_user_id=auth.user.id,
            note=payload.note.strip(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    gw_req = db.scalar(select(GatewayRequest).where(GatewayRequest.request_id == request_id))
    if gw_req is not None:
        gw_req.accounting_state = res.status
        gw_req.estimated_cost_micros = res.settled_micros

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="accounting.resolve_unresolved",
        target_type="request",
        target_id=request_id,
        metadata={"action": payload.action, "settled_usd": payload.settled_usd},
    )
    db.commit()
    return {"request_id": request_id, "status": res.status, "settled_micros": res.settled_micros}


# ---------------- AUDIT LOGS & SETTINGS ----------------


@router.get("/audit-logs")
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    total = int(
        db.scalar(
            select(func.count(AuditEvent.id)).where(AuditEvent.organization_id == auth.organization_id)
        )
        or 0
    )
    rows = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.organization_id == auth.organization_id)
        .order_by(AuditEvent.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": e.id,
                "actor_user_id": e.actor_user_id,
                "actor_role": e.actor_role,
                "action": e.action,
                "target_type": e.target_type,
                "target_id": e.target_id,
                "metadata": e.metadata_json,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ],
    }


@router.get("/settings")
def get_admin_settings(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    org = db.get(Organization, auth.organization_id) if auth.organization_id else None
    pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
    acct = (
        get_or_create_budget_account(db, "organization", org.id, pool=pool)
        if org
        else None
    )
    sim_acct = get_or_create_budget_account(db, "organization", org.id, pool="simulated") if org else None
    live_acct = get_or_create_budget_account(db, "organization", org.id, pool="live") if org else None
    return {
        "operating_mode": settings.operating_mode,
        "app_env": settings.app_env,
        "is_demo_mode": settings.is_demo_mode,
        "live_gemini_configured": bool(settings.gemini_api_key) if settings.allow_host_gemini_key_fallback else False,
        "rate_limit_backend": "redis" if settings.redis_url else "in_memory",
        "organization": {
            "id": org.id if org else None,
            "name": org.name if org else "QuotaForge Org",
            "is_demo": org.is_demo if org else False,
            "operating_mode": org.operating_mode if org else "simulated",
            "budget_pool": pool,
            "allocated_usd": micros_to_usd_str(acct.allocated_micros) if acct else "0.000000",
            "consumed_usd": micros_to_usd_str(acct.consumed_micros) if acct else "0.000000",
            "reserved_usd": micros_to_usd_str(acct.reserved_micros) if acct else "0.000000",
            "available_usd": micros_to_usd_str(available_micros(acct)) if acct else "0.000000",
            "simulated_available_usd": micros_to_usd_str(available_micros(sim_acct)) if sim_acct else "0.000000",
            "live_available_usd": micros_to_usd_str(available_micros(live_acct)) if live_acct else "0.000000",
        },
    }


@router.post("/settings/org-budget")
def adjust_org_budget(
    payload: AdjustOrgBudgetRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, auth.organization_id) if auth.organization_id else None
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found.")
    pool = "simulated" if (org.is_demo or org.operating_mode == "simulated") else "live"
    try:
        acct = allocate_or_adjust_budget(
            db,
            scope_type="organization",
            scope_id=org.id,
            delta_micros=_usd_to_micros(payload.delta_usd),
            description=payload.reason.strip(),
            actor_user_id=auth.user.id,
            entry_type="adjustment",
            pool=pool,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="settings.org_budget_adjust",
        target_type="organization",
        target_id=org.id,
        metadata={"delta_usd": payload.delta_usd, "reason": payload.reason, "pool": pool},
    )
    db.commit()
    return {
        "allocated_usd": micros_to_usd_str(acct.allocated_micros),
        "available_usd": micros_to_usd_str(available_micros(acct)),
    }


@router.post("/demo/reset")
def reset_demo_data(
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    if not settings.is_demo_mode or not (auth.organization and auth.organization.is_demo):
        raise HTTPException(
            status_code=403,
            detail="Demo data reset is only permitted for the Demo Organization in DEMO mode.",
        )
    from app.database.seed import seed_demo_database

    seed_demo_database(db, force_reset=True)
    demo_org = db.scalar(select(Organization).where(Organization.is_demo == True).limit(1))  # noqa: E712
    record_audit_event(
        db,
        organization_id=demo_org.id if demo_org else None,
        actor_user_id=None,  # original demo admin session row was replaced by reset
        actor_role="admin",
        action="demo.reset",
        target_type="organization",
        target_id=demo_org.id if demo_org else "demo",
    )
    db.commit()
    return {"status": "demo_data_reset"}
