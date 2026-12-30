"""Admin Program management, bulk credit operations, and completion reports."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.ledger import allocate_or_adjust_budget, available_micros, get_or_create_budget_account
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.service import micros_to_usd_str
from app.models import ApiKey, BudgetAccount, GatewayRequest, Organization, ParticipantProfile, Program
from app.security.deps import AuthContext, require_admin, require_admin_csrf
from app.security.redaction import sanitize_csv_cell
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/admin/programs", tags=["Admin Programs"])


def _usd_to_micros(usd: float) -> int:
    return int((Decimal(str(usd)) * Decimal("1000000")).quantize(Decimal("1")))


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "program"


class CreateProgramRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    starts_at: datetime
    ends_at: datetime
    total_budget_usd: float = Field(gt=0, le=10_000_000)
    default_participant_budget_usd: float = Field(ge=0, le=1_000_000)
    allowed_models: list[str] = Field(min_length=1)
    rpm_limit: int = Field(default=30, ge=1, le=10000)
    tpm_limit: int = Field(default=60000, ge=100, le=10_000_000)
    max_output_tokens: int = Field(default=1024, ge=16, le=32768)
    max_daily_cost_usd: float | None = Field(default=None, ge=0)
    auto_fund_simulated: bool = False


class UpdateProgramRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    ends_at: datetime | None = None
    total_budget_usd: float | None = Field(default=None, gt=0)
    default_participant_budget_usd: float | None = Field(default=None, ge=0)
    allowed_models: list[str] | None = None
    rpm_limit: int | None = Field(default=None, ge=1, le=10000)
    tpm_limit: int | None = Field(default=None, ge=100, le=10_000_000)
    max_output_tokens: int | None = Field(default=None, ge=16, le=32768)
    max_daily_cost_usd: float | None = Field(default=None, ge=0)


class BulkCreditsRequest(BaseModel):
    action: str = Field(
        pattern="^(allocate_equal|adjust_selected|pause_all_keys|resume_all_keys|extend_expiry)$"
    )
    preview: bool = True
    amount_usd: float | None = None
    participant_ids: list[int] | None = None
    extend_days: int | None = Field(default=None, ge=1, le=365)


def _serialize_program(db: Session, prog: Program) -> dict:
    acct = get_or_create_budget_account(db, "program", prog.id, prog.total_budget_micros)
    avail = available_micros(acct)
    p_count = int(
        db.scalar(
            select(func.count(ParticipantProfile.id)).where(ParticipantProfile.program_id == prog.id)
        )
        or 0
    )
    req_count = int(
        db.scalar(select(func.count(GatewayRequest.id)).where(GatewayRequest.program_id == prog.id))
        or 0
    )
    return {
        "id": prog.id,
        "name": prog.name,
        "slug": prog.slug,
        "description": prog.description,
        "status": prog.status,
        "starts_at": prog.starts_at.isoformat(),
        "ends_at": prog.ends_at.isoformat(),
        "total_budget_micros": acct.allocated_micros,
        "total_budget_usd": micros_to_usd_str(acct.allocated_micros),
        "consumed_micros": acct.consumed_micros,
        "consumed_usd": micros_to_usd_str(acct.consumed_micros),
        "reserved_micros": acct.reserved_micros,
        "reserved_usd": micros_to_usd_str(acct.reserved_micros),
        "available_micros": avail,
        "available_usd": micros_to_usd_str(avail),
        "default_participant_budget_usd": micros_to_usd_str(prog.default_participant_budget_micros),
        "allowed_models": prog.allowed_models_json,
        "rpm_limit": prog.rpm_limit,
        "tpm_limit": prog.tpm_limit,
        "max_output_tokens": prog.max_output_tokens,
        "max_daily_cost_usd": micros_to_usd_str(prog.max_daily_cost_micros),
        "participant_count": p_count,
        "request_count": req_count,
        "created_at": prog.created_at.isoformat(),
    }


@router.get("")
def list_programs(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    programs = db.scalars(
        select(Program)
        .where(Program.organization_id == auth.organization_id)
        .order_by(Program.created_at.desc())
    ).all()
    return {"items": [_serialize_program(db, p) for p in programs]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_program(
    payload: CreateProgramRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    starts = ensure_utc(payload.starts_at) or utcnow()
    ends = ensure_utc(payload.ends_at) or utcnow()
    if ends <= starts:
        raise HTTPException(status_code=400, detail="ends_at must be after starts_at.")

    org_id = auth.organization_id
    assert org_id is not None

    base_slug = _slugify(payload.name)
    slug = base_slug
    idx = 2
    while db.scalar(select(Program).where(Program.slug == slug)) is not None:
        slug = f"{base_slug}-{idx}"
        idx += 1

    total_micros = _usd_to_micros(payload.total_budget_usd)
    default_micros = _usd_to_micros(payload.default_participant_budget_usd)
    daily_micros = (
        _usd_to_micros(payload.max_daily_cost_usd)
        if payload.max_daily_cost_usd is not None
        else None
    )

    prog = Program(
        organization_id=org_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        status="active" if ends > utcnow() else "expired",
        starts_at=starts,
        ends_at=ends,
        total_budget_micros=total_micros,
        default_participant_budget_micros=default_micros,
        allowed_models_json=payload.allowed_models,
        rpm_limit=payload.rpm_limit,
        tpm_limit=payload.tpm_limit,
        max_output_tokens=payload.max_output_tokens,
        max_daily_cost_micros=daily_micros,
    )
    db.add(prog)
    db.flush()

    org = db.get(Organization, org_id)
    pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
    allocate_or_adjust_budget(
        db,
        scope_type="program",
        scope_id=prog.id,
        delta_micros=total_micros,
        description=f"Initial allocation for program '{prog.name}' ({pool})",
        actor_user_id=auth.user.id,
        entry_type="allocation",
        pool=pool,
    )
    # QF-P1-14: Never silently mint organization balance. Only fund simulated pool when explicitly requested.
    if (
        payload.auto_fund_simulated
        and org is not None
        and not org.is_demo
        and org.operating_mode == "simulated"
    ):
        org_acct = get_or_create_budget_account(db, "organization", org.id, 0, pool="simulated")
        if available_micros(org_acct) < total_micros:
            topup = total_micros - available_micros(org_acct)
            allocate_or_adjust_budget(
                db,
                scope_type="organization",
                scope_id=org.id,
                delta_micros=topup,
                description=f"Explicit simulated test-credit funding for program '{prog.name}'",
                actor_user_id=auth.user.id,
                entry_type="allocation",
                pool="simulated",
            )
    record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="program.create",
        target_type="program",
        target_id=prog.id,
        metadata={"name": prog.name, "total_budget_usd": payload.total_budget_usd},
    )
    db.commit()
    db.refresh(prog)
    return _serialize_program(db, prog)


def _get_org_program(db: Session, program_id: int, org_id: int | None) -> Program:
    prog = db.get(Program, program_id)
    if prog is None or prog.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Program not found.")
    return prog


@router.get("/{program_id}")
def get_program(
    program_id: int,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    prog = _get_org_program(db, program_id, auth.organization_id)
    return _serialize_program(db, prog)


@router.patch("/{program_id}")
def update_program(
    program_id: int,
    payload: UpdateProgramRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prog = _get_org_program(db, program_id, auth.organization_id)

    if payload.name is not None:
        prog.name = payload.name.strip()
    if payload.description is not None:
        prog.description = payload.description.strip()
    if payload.ends_at is not None:
        prog.ends_at = ensure_utc(payload.ends_at) or prog.ends_at
        if prog.ends_at > utcnow() and prog.status == "expired":
            prog.status = "active"
    if payload.default_participant_budget_usd is not None:
        prog.default_participant_budget_micros = _usd_to_micros(payload.default_participant_budget_usd)
    if payload.allowed_models is not None:
        prog.allowed_models_json = payload.allowed_models
    if payload.rpm_limit is not None:
        prog.rpm_limit = payload.rpm_limit
    if payload.tpm_limit is not None:
        prog.tpm_limit = payload.tpm_limit
    if payload.max_output_tokens is not None:
        prog.max_output_tokens = payload.max_output_tokens
    if payload.max_daily_cost_usd is not None:
        prog.max_daily_cost_micros = _usd_to_micros(payload.max_daily_cost_usd)

    if payload.total_budget_usd is not None:
        org = db.get(Organization, prog.organization_id)
        pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
        new_total = _usd_to_micros(payload.total_budget_usd)
        acct = get_or_create_budget_account(db, "program", prog.id, pool=pool)
        delta = new_total - acct.allocated_micros
        if delta != 0:
            allocate_or_adjust_budget(
                db,
                scope_type="program",
                scope_id=prog.id,
                delta_micros=delta,
                description=f"Program budget updated to ${payload.total_budget_usd:.2f}",
                actor_user_id=auth.user.id,
                entry_type="adjustment",
                pool=pool,
            )
        prog.total_budget_micros = new_total

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="program.update",
        target_type="program",
        target_id=prog.id,
    )
    db.commit()
    db.refresh(prog)
    return _serialize_program(db, prog)


@router.post("/{program_id}/pause")
def pause_program(
    program_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prog = _get_org_program(db, program_id, auth.organization_id)
    prog.status = "paused"
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="program.pause",
        target_type="program",
        target_id=prog.id,
    )
    db.commit()
    return _serialize_program(db, prog)


@router.post("/{program_id}/resume")
def resume_program(
    program_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prog = _get_org_program(db, program_id, auth.organization_id)
    if (ensure_utc(prog.ends_at) or utcnow()) <= utcnow():
        raise HTTPException(status_code=400, detail="Cannot resume an expired program; extend ends_at first.")
    prog.status = "active"
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="program.resume",
        target_type="program",
        target_id=prog.id,
    )
    db.commit()
    return _serialize_program(db, prog)


@router.post("/{program_id}/bulk-credits")
def bulk_credit_management(
    program_id: int,
    payload: BulkCreditsRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prog = _get_org_program(db, program_id, auth.organization_id)

    p_query = select(ParticipantProfile).where(ParticipantProfile.program_id == prog.id)
    if payload.participant_ids:
        p_query = p_query.where(ParticipantProfile.id.in_(payload.participant_ids))
    participants = db.scalars(p_query).all()

    if payload.preview:
        return {
            "preview": True,
            "action": payload.action,
            "affected_participants": len(participants),
            "amount_usd": payload.amount_usd,
            "extend_days": payload.extend_days,
        }

    org = db.get(Organization, prog.organization_id)
    pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
    affected = 0
    if payload.action in ("allocate_equal", "adjust_selected"):
        if payload.amount_usd is None:
            raise HTTPException(status_code=400, detail="amount_usd is required.")
        delta = _usd_to_micros(payload.amount_usd)
        for p in participants:
            try:
                allocate_or_adjust_budget(
                    db,
                    scope_type="participant",
                    scope_id=p.id,
                    delta_micros=delta,
                    description=f"Bulk program adjustment ({payload.action})",
                    actor_user_id=auth.user.id,
                    entry_type="adjustment",
                    pool=pool,
                )
                affected += 1
            except ValueError:
                continue
    elif payload.action == "pause_all_keys":
        keys = db.scalars(
            select(ApiKey).where(ApiKey.program_id == prog.id, ApiKey.status == "active")
        ).all()
        for k in keys:
            k.status = "paused"
            affected += 1
    elif payload.action == "resume_all_keys":
        keys = db.scalars(
            select(ApiKey).where(ApiKey.program_id == prog.id, ApiKey.status == "paused")
        ).all()
        for k in keys:
            k.status = "active"
            affected += 1
    elif payload.action == "extend_expiry":
        days = payload.extend_days or 7
        prog.ends_at = (ensure_utc(prog.ends_at) or utcnow()) + timedelta(days=days)
        for p in participants:
            if p.expires_at:
                p.expires_at = (ensure_utc(p.expires_at) or utcnow()) + timedelta(days=days)
            affected += 1

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action=f"program.bulk_{payload.action}",
        target_type="program",
        target_id=prog.id,
        metadata={"affected": affected, "amount_usd": payload.amount_usd},
    )
    db.commit()
    return {"preview": False, "action": payload.action, "affected_count": affected}


@router.get("/{program_id}/report.csv")
def export_program_completion_report(
    program_id: int,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    prog = _get_org_program(db, program_id, auth.organization_id)

    participants = db.scalars(
        select(ParticipantProfile).where(ParticipantProfile.program_id == prog.id)
    ).all()
    p_ids = [p.id for p in participants]
    total_allocated = 0
    total_consumed = 0
    if p_ids:
        accts = db.scalars(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant",
                BudgetAccount.scope_id.in_(p_ids),
            )
        ).all()
        total_allocated = sum(a.allocated_micros for a in accts)
        total_consumed = sum(a.consumed_micros for a in accts)

    reqs = db.scalars(
        select(GatewayRequest).where(GatewayRequest.program_id == prog.id)
    ).all()
    total_reqs = len(reqs)
    success_reqs = sum(1 for r in reqs if r.status == "success")
    failed_reqs = total_reqs - success_reqs
    in_tok = sum(r.input_tokens or 0 for r in reqs)
    out_tok = sum(r.output_tokens or 0 for r in reqs)
    est_spend = sum(r.estimated_cost_micros or 0 for r in reqs)

    model_counts: dict[str, int] = {}
    for r in reqs:
        model_counts[r.model_id] = model_counts.get(r.model_id, 0) + 1

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Metric", "Value"])
    rows = [
        ("Program Name", prog.name),
        ("Program Status", prog.status),
        ("Total Participants", len(participants)),
        ("Active Participants", sum(1 for p in participants if p.status == "active")),
        ("Total Requests", total_reqs),
        ("Successful Requests", success_reqs),
        ("Failed Requests", failed_reqs),
        ("Total Input Tokens", in_tok),
        ("Total Output Tokens", out_tok),
        ("Estimated Spending (USD)", micros_to_usd_str(est_spend) or "0.000000"),
        ("Total Participant Allocated (USD)", micros_to_usd_str(total_allocated) or "0.000000"),
        ("Unused Participant Allocation (USD)", micros_to_usd_str(max(0, total_allocated - total_consumed)) or "0.000000"),
        ("Model Distribution", "; ".join(f"{k}:{v}" for k, v in model_counts.items()) or "None"),
    ]
    for k, v in rows:
        writer.writerow([sanitize_csv_cell(k), sanitize_csv_cell(v)])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{prog.slug}-report.csv"'},
    )
