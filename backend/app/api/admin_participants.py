"""Admin Participant management and CSV bulk onboarding endpoints."""

from __future__ import annotations

import csv
import io
import re
import secrets
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.accounting.ledger import allocate_or_adjust_budget, available_micros, get_or_create_budget_account
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.service import micros_to_usd_str
from app.models import ApiKey, GatewayRequest, Organization, OrganizationMembership, ParticipantProfile, Program, User
from app.security.deps import AuthContext, require_admin, require_admin_csrf
from app.security.passwords import hash_password
from app.security.redaction import sanitize_csv_cell
from app.security.tokens import generate_api_key
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/admin/participants", tags=["Admin Participants"])

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _usd_to_micros(usd: float) -> int:
    return int((Decimal(str(usd)) * Decimal("1000000")).quantize(Decimal("1")))


class CreateParticipantRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    program_id: int
    budget_usd: float = Field(ge=0, le=1_000_000)
    expires_at: datetime | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    generate_initial_key: bool = True

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class UpdateParticipantRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    program_id: int | None = None
    expires_at: datetime | None = None
    allow_self_key_rotation: bool | None = None


class AdjustBudgetRequest(BaseModel):
    delta_usd: float = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(min_length=2, max_length=255)


class CsvImportRow(BaseModel):
    name: str
    email: str
    program: str
    budget: float
    expiry_date: str | None = None


class CsvConfirmImportRequest(BaseModel):
    rows: list[CsvImportRow] = Field(min_length=1, max_length=1000)


def _org_pool(db: Session, org_id: int | None) -> str:
    org = db.get(Organization, org_id) if org_id else None
    return "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"


def _serialize_participant(db: Session, prof: ParticipantProfile) -> dict:
    user = db.get(User, prof.user_id)
    prog = db.get(Program, prof.program_id)
    acct = get_or_create_budget_account(
        db, "participant", prof.id, pool=_org_pool(db, prof.organization_id)
    )
    avail = available_micros(acct)
    req_count = int(
        db.scalar(
            select(func.count(GatewayRequest.id)).where(GatewayRequest.participant_id == prof.id)
        )
        or 0
    )
    keys_count = int(
        db.scalar(
            select(func.count(ApiKey.id)).where(
                ApiKey.participant_id == prof.id, ApiKey.status == "active"
            )
        )
        or 0
    )
    return {
        "id": prof.id,
        "user_id": prof.user_id,
        "name": user.name if user else "",
        "email": user.email if user else "",
        "program_id": prof.program_id,
        "program_name": prog.name if prog else "",
        "status": prof.status,
        "allow_self_key_rotation": prof.allow_self_key_rotation,
        "expires_at": prof.expires_at.isoformat() if prof.expires_at else None,
        "last_activity_at": prof.last_activity_at.isoformat() if prof.last_activity_at else None,
        "allocated_micros": acct.allocated_micros,
        "allocated_usd": micros_to_usd_str(acct.allocated_micros),
        "consumed_micros": acct.consumed_micros,
        "consumed_usd": micros_to_usd_str(acct.consumed_micros),
        "reserved_micros": acct.reserved_micros,
        "available_micros": avail,
        "available_usd": micros_to_usd_str(avail),
        "request_count": req_count,
        "active_keys_count": keys_count,
        "created_at": prof.created_at.isoformat(),
    }


@router.get("")
def list_participants(
    search: str | None = Query(default=None),
    program_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    org_id = auth.organization_id
    stmt = (
        select(ParticipantProfile)
        .join(User, User.id == ParticipantProfile.user_id)
        .where(ParticipantProfile.organization_id == org_id)
    )
    count_stmt = (
        select(func.count(ParticipantProfile.id))
        .join(User, User.id == ParticipantProfile.user_id)
        .where(ParticipantProfile.organization_id == org_id)
    )

    if search and search.strip():
        like = f"%{search.strip()}%"
        cond = or_(User.name.ilike(like), User.email.ilike(like))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if program_id is not None:
        stmt = stmt.where(ParticipantProfile.program_id == program_id)
        count_stmt = count_stmt.where(ParticipantProfile.program_id == program_id)
    if status_filter:
        stmt = stmt.where(ParticipantProfile.status == status_filter)
        count_stmt = count_stmt.where(ParticipantProfile.status == status_filter)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(ParticipantProfile.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_participant(db, r) for r in rows],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_participant(
    payload: CreateParticipantRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    email = payload.email.lower().strip()
    # QF-P2-17: Scope conflict detection to the current organization; avoid cross-org email probing
    existing_in_org = db.scalar(
        select(ParticipantProfile)
        .join(User, User.id == ParticipantProfile.user_id)
        .where(
            ParticipantProfile.organization_id == auth.organization_id,
            User.email == email,
        )
    )
    if existing_in_org is not None:
        raise HTTPException(
            status_code=409, detail="This email is already enrolled in your organization."
        )
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=409,
            detail="Unable to directly create account for this email. Use the Invitations page to invite an existing QuotaForge user.",
        )

    prog = db.get(Program, payload.program_id)
    if prog is None or prog.organization_id != auth.organization_id:
        raise HTTPException(status_code=404, detail="Program not found.")

    raw_pw = payload.password or secrets.token_urlsafe(16)
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(raw_pw),
        role="participant",
        is_active=True,
        email_verified=True,
        email_verified_at=utcnow(),
    )
    db.add(user)
    db.flush()
    db.add(
        OrganizationMembership(
            organization_id=prog.organization_id,
            user_id=user.id,
            role="participant",
            is_active=True,
        )
    )

    prof = ParticipantProfile(
        user_id=user.id,
        organization_id=prog.organization_id,
        program_id=prog.id,
        status="active",
        expires_at=ensure_utc(payload.expires_at) or prog.ends_at,
    )
    db.add(prof)
    db.flush()

    budget_micros = _usd_to_micros(payload.budget_usd)
    pool = _org_pool(db, prog.organization_id)
    allocate_or_adjust_budget(
        db,
        scope_type="participant",
        scope_id=prof.id,
        delta_micros=budget_micros,
        description=f"Initial allocation for {email}",
        actor_user_id=auth.user.id,
        entry_type="allocation",
        pool=pool,
    )

    initial_key_plain = None
    if payload.generate_initial_key:
        org = db.get(Organization, prog.organization_id)
        key_mode = "live" if (org and not org.is_demo and org.operating_mode == "live") else "demo"
        gen = generate_api_key(key_mode)
        db.add(
            ApiKey(
                participant_id=prof.id,
                program_id=prog.id,
                name="Default Key",
                key_prefix=gen.prefix,
                masked_key=gen.masked,
                key_hash=gen.key_hash,
                status="active",
                expires_at=prof.expires_at,
            )
        )
        initial_key_plain = gen.plaintext

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.create",
        target_type="participant",
        target_id=prof.id,
        metadata={"email": email, "program_id": prog.id, "budget_usd": payload.budget_usd},
    )
    db.commit()
    db.refresh(prof)
    data = _serialize_participant(db, prof)
    if initial_key_plain:
        data["initial_plaintext_key"] = initial_key_plain
    return data


@router.get("/csv-template")
def download_csv_template(_auth: AuthContext = Depends(require_admin)) -> Response:
    content = (
        "name,email,program,budget,expiry_date\n"
        "Aarav Sharma,aarav.sharma@example.edu,AI Developer Talent Hunt,15.00,2027-01-31\n"
        "Priya Nair,priya.nair@example.edu,Student AI Bootcamp,10.00,2027-01-31\n"
    )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="quotaforge-participants-template.csv"'},
    )


@router.post("/csv-preview")
async def preview_csv_import(
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file.")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV file exceeds 2 MB limit.")

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    required_cols = {"name", "email", "program", "budget"}
    if not reader.fieldnames or not required_cols.issubset({f.strip().lower() for f in reader.fieldnames}):
        raise HTTPException(
            status_code=400,
            detail="CSV must include columns: name, email, program, budget (optional: expiry_date).",
        )

    programs_by_key: dict[str, Program] = {}
    for p in db.scalars(select(Program).where(Program.organization_id == auth.organization_id)).all():
        programs_by_key[p.name.lower()] = p
        programs_by_key[p.slug.lower()] = p

    existing_emails = {
        e.lower()
        for e in db.scalars(
            select(User.email)
            .join(ParticipantProfile, ParticipantProfile.user_id == User.id)
            .where(ParticipantProfile.organization_id == auth.organization_id)
        ).all()
    }
    seen_emails: set[str] = set()
    preview_rows = []
    valid_count = 0
    invalid_count = 0

    for idx, row in enumerate(reader, start=1):
        norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        name = norm.get("name", "")
        email = norm.get("email", "").lower()
        prog_ref = norm.get("program", "")
        budget_str = norm.get("budget", "")
        expiry_str = norm.get("expiry_date", "")

        errors: list[str] = []
        if len(name) < 2:
            errors.append("Name must be at least 2 characters.")
        if not _EMAIL_RE.match(email):
            errors.append("Invalid email format.")
        elif email in existing_emails:
            errors.append("Participant email already exists.")
        elif email in seen_emails:
            errors.append("Duplicate email in CSV.")
        seen_emails.add(email)

        prog = programs_by_key.get(prog_ref.lower())
        if prog is None:
            errors.append(f"Program '{prog_ref}' not found.")

        budget_val = 0.0
        try:
            budget_val = float(budget_str)
            if budget_val < 0:
                errors.append("Budget must be non-negative.")
        except ValueError:
            errors.append("Budget must be a valid number.")

        if expiry_str:
            try:
                datetime.fromisoformat(expiry_str)
            except ValueError:
                errors.append("Invalid expiry_date (use YYYY-MM-DD).")

        is_valid = len(errors) == 0
        if is_valid:
            valid_count += 1
        else:
            invalid_count += 1

        preview_rows.append(
            {
                "row_number": idx,
                "name": name,
                "email": email,
                "program": prog_ref,
                "budget": budget_val if not errors or "Budget" not in "".join(errors) else 0.0,
                "expiry_date": expiry_str or None,
                "valid": is_valid,
                "errors": errors,
            }
        )

    return {
        "total_rows": len(preview_rows),
        "valid_rows": valid_count,
        "invalid_rows": invalid_count,
        "rows": preview_rows,
    }


@router.post("/csv-import")
def confirm_csv_import(
    payload: CsvConfirmImportRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    programs_by_key: dict[str, Program] = {}
    for p in db.scalars(select(Program).where(Program.organization_id == auth.organization_id)).all():
        programs_by_key[p.name.lower()] = p
        programs_by_key[p.slug.lower()] = p

    imported = 0
    failed: list[dict] = []

    for row in payload.rows:
        email = row.email.lower().strip()
        prog = programs_by_key.get(row.program.lower().strip())
        if prog is None or not _EMAIL_RE.match(email) or row.budget < 0:
            failed.append({"email": email, "reason": "Validation failed"})
            continue
        if db.scalar(select(User).where(User.email == email)) is not None:
            failed.append({"email": email, "reason": "Already exists"})
            continue

        exp = prog.ends_at
        if row.expiry_date:
            try:
                exp = ensure_utc(datetime.fromisoformat(row.expiry_date)) or prog.ends_at
            except ValueError:
                failed.append({"email": email, "reason": "Invalid expiry_date"})
                continue

        user = User(
            email=email,
            name=row.name.strip(),
            password_hash=hash_password(secrets.token_urlsafe(16)),
            role="participant",
            is_active=True,
            email_verified=True,
            email_verified_at=utcnow(),
        )
        db.add(user)
        db.flush()
        db.add(
            OrganizationMembership(
                organization_id=prog.organization_id,
                user_id=user.id,
                role="participant",
                is_active=True,
            )
        )

        prof = ParticipantProfile(
            user_id=user.id,
            organization_id=prog.organization_id,
            program_id=prog.id,
            status="active",
            expires_at=exp,
        )
        db.add(prof)
        db.flush()

        allocate_or_adjust_budget(
            db,
            scope_type="participant",
            scope_id=prof.id,
            delta_micros=_usd_to_micros(row.budget),
            description=f"CSV bulk import allocation for {email}",
            actor_user_id=auth.user.id,
            entry_type="allocation",
            pool=_org_pool(db, prog.organization_id),
        )
        imported += 1

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.csv_import",
        target_type="participant",
        target_id="bulk",
        metadata={"imported": imported, "failed": len(failed)},
    )
    db.commit()
    return {"imported_count": imported, "failed_count": len(failed), "failed": failed}


@router.get("/export.csv")
def export_participants_csv(
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    rows = db.scalars(
        select(ParticipantProfile)
        .where(ParticipantProfile.organization_id == auth.organization_id)
        .order_by(ParticipantProfile.id.asc())
    ).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["ID", "Name", "Email", "Program", "Status", "Allocated USD", "Consumed USD", "Available USD"]
    )
    for prof in rows:
        item = _serialize_participant(db, prof)
        writer.writerow(
            [
                sanitize_csv_cell(item["id"]),
                sanitize_csv_cell(item["name"]),
                sanitize_csv_cell(item["email"]),
                sanitize_csv_cell(item["program_name"]),
                sanitize_csv_cell(item["status"]),
                sanitize_csv_cell(item["allocated_usd"]),
                sanitize_csv_cell(item["consumed_usd"]),
                sanitize_csv_cell(item["available_usd"]),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="quotaforge-participants-export.csv"'},
    )


def _get_org_participant(db: Session, participant_id: int, org_id: int | None) -> ParticipantProfile:
    prof = db.get(ParticipantProfile, participant_id)
    if prof is None or prof.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Participant not found.")
    return prof


@router.get("/{participant_id}")
def get_participant_detail(
    participant_id: int,
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    prof = _get_org_participant(db, participant_id, auth.organization_id)

    keys = db.scalars(
        select(ApiKey).where(ApiKey.participant_id == prof.id).order_by(ApiKey.created_at.desc())
    ).all()
    reqs = db.scalars(
        select(GatewayRequest)
        .where(GatewayRequest.participant_id == prof.id)
        .order_by(GatewayRequest.created_at.desc())
        .limit(25)
    ).all()

    data = _serialize_participant(db, prof)
    data["api_keys"] = [
        {
            "id": k.id,
            "name": k.name,
            "masked_key": k.masked_key,
            "status": k.status,
            "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "created_at": k.created_at.isoformat(),
        }
        for k in keys
    ]
    data["recent_requests"] = [
        {
            "request_id": r.request_id,
            "model_id": r.model_id,
            "status": r.status,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "estimated_cost_usd": micros_to_usd_str(r.estimated_cost_micros),
            "latency_ms": r.latency_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in reqs
    ]
    return data


@router.patch("/{participant_id}")
def update_participant(
    participant_id: int,
    payload: UpdateParticipantRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prof = _get_org_participant(db, participant_id, auth.organization_id)
    user = db.get(User, prof.user_id)
    if payload.name is not None and user is not None:
        user.name = payload.name.strip()
    if payload.program_id is not None:
        prog = db.get(Program, payload.program_id)
        if prog is None or prog.organization_id != auth.organization_id:
            raise HTTPException(status_code=404, detail="Program not found.")
        prof.program_id = payload.program_id
    if payload.expires_at is not None:
        prof.expires_at = ensure_utc(payload.expires_at)
    if payload.allow_self_key_rotation is not None:
        prof.allow_self_key_rotation = payload.allow_self_key_rotation

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.update",
        target_type="participant",
        target_id=prof.id,
    )
    db.commit()
    return _serialize_participant(db, prof)


@router.post("/{participant_id}/budget")
def adjust_participant_budget(
    participant_id: int,
    payload: AdjustBudgetRequest,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prof = _get_org_participant(db, participant_id, auth.organization_id)

    delta = _usd_to_micros(payload.delta_usd)
    try:
        allocate_or_adjust_budget(
            db,
            scope_type="participant",
            scope_id=prof.id,
            delta_micros=delta,
            description=payload.reason.strip(),
            actor_user_id=auth.user.id,
            entry_type="adjustment",
            pool=_org_pool(db, prof.organization_id),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.budget_adjust",
        target_type="participant",
        target_id=prof.id,
        metadata={"delta_usd": payload.delta_usd, "reason": payload.reason},
    )
    db.commit()
    return _serialize_participant(db, prof)


@router.post("/{participant_id}/suspend")
def suspend_participant(
    participant_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prof = _get_org_participant(db, participant_id, auth.organization_id)
    prof.status = "suspended"
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.suspend",
        target_type="participant",
        target_id=prof.id,
    )
    db.commit()
    return _serialize_participant(db, prof)


@router.post("/{participant_id}/activate")
def activate_participant(
    participant_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prof = _get_org_participant(db, participant_id, auth.organization_id)
    prof.status = "active"
    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.activate",
        target_type="participant",
        target_id=prof.id,
    )
    db.commit()
    return _serialize_participant(db, prof)


@router.post("/{participant_id}/revoke")
def revoke_participant(
    participant_id: int,
    auth: AuthContext = Depends(require_admin_csrf),
    db: Session = Depends(get_db),
) -> dict:
    prof = _get_org_participant(db, participant_id, auth.organization_id)
    prof.status = "revoked"
    now = utcnow()
    for key in db.scalars(
        select(ApiKey).where(ApiKey.participant_id == prof.id, ApiKey.status == "active")
    ).all():
        key.status = "revoked"
        key.revoked_at = now

    record_audit_event(
        db,
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        actor_role="admin",
        action="participant.revoke",
        target_type="participant",
        target_id=prof.id,
    )
    db.commit()
    return _serialize_participant(db, prof)
