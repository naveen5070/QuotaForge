"""Admin analytics, usage warnings, and hackathon budget simulator endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.ledger import available_micros
from app.core.config import get_settings
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.service import micros_to_usd_str
from app.models import (
    ApiKey,
    BudgetAccount,
    BudgetReservation,
    GatewayRequest,
    ModelPricingVersion,
    Organization,
    ParticipantProfile,
    Program,
    User,
)
from app.security.deps import AuthContext, require_admin

router = APIRouter(prefix="/api/admin", tags=["Admin Analytics"])


class BudgetSimulatorRequest(BaseModel):
    total_budget_usd: float = Field(gt=0, le=10_000_000)
    participant_count: int = Field(ge=1, le=50000)
    duration_days: int = Field(ge=1, le=365)
    requests_per_participant: int = Field(ge=1, le=100000)
    avg_input_tokens: int = Field(ge=1, le=200000)
    avg_output_tokens: int = Field(ge=1, le=64000)
    model_id: str = Field(min_length=1, max_length=100)


@router.get("/analytics/overview")
def analytics_overview(
    days: int | None = Query(default=30, ge=1, le=365),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    program_id: int | None = Query(default=None),
    model_id: str | None = Query(default=None),
    participant_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    org_id = auth.organization_id
    assert org_id is not None
    now = utcnow()
    if start_date:
        try:
            start_dt = ensure_utc(datetime.fromisoformat(start_date)) or (now - timedelta(days=30))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid start_date format. Use ISO date (YYYY-MM-DD).") from exc
    else:
        start_dt = now - timedelta(days=days or 30)
    if end_date:
        try:
            parsed_end = ensure_utc(datetime.fromisoformat(end_date))
            end_dt = parsed_end if parsed_end is not None else now
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid end_date format. Use ISO date (YYYY-MM-DD).") from exc
    else:
        end_dt = now

    req_query = select(GatewayRequest).where(
        GatewayRequest.organization_id == org_id,
        GatewayRequest.created_at >= start_dt,
        GatewayRequest.created_at <= end_dt,
    )
    if program_id is not None:
        req_query = req_query.where(GatewayRequest.program_id == program_id)
    if model_id:
        req_query = req_query.where(GatewayRequest.model_id == model_id)
    if participant_id is not None:
        req_query = req_query.where(GatewayRequest.participant_id == participant_id)
    if status_filter:
        req_query = req_query.where(GatewayRequest.status == status_filter)

    requests_rows = db.scalars(req_query.order_by(GatewayRequest.created_at.asc())).all()

    p_query = select(ParticipantProfile).where(ParticipantProfile.organization_id == org_id)
    if program_id is not None:
        p_query = p_query.where(ParticipantProfile.program_id == program_id)
    participants = db.scalars(p_query).all()
    total_participants = len(participants)
    active_participants = sum(1 for p in participants if p.status == "active")

    k_query = (
        select(func.count(ApiKey.id))
        .join(Program, Program.id == ApiKey.program_id)
        .where(Program.organization_id == org_id, ApiKey.status == "active")
    )
    if program_id is not None:
        k_query = k_query.where(ApiKey.program_id == program_id)
    active_keys = int(db.scalar(k_query) or 0)

    total_requests = len(requests_rows)
    successful_requests = sum(1 for r in requests_rows if r.status == "success")
    failed_requests = total_requests - successful_requests
    total_input_tokens = sum(r.input_tokens or 0 for r in requests_rows)
    total_output_tokens = sum(r.output_tokens or 0 for r in requests_rows)
    total_cost_micros = sum(r.estimated_cost_micros or 0 for r in requests_rows)

    latencies = sorted(r.latency_ms for r in requests_rows if r.latency_ms > 0)
    avg_latency_ms = int(sum(latencies) / len(latencies)) if latencies else 0
    p95_latency_ms = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0

    success_latencies = sorted(r.latency_ms for r in requests_rows if r.status == "success" and r.latency_ms > 0)
    completed_avg_latency_ms = int(sum(success_latencies) / len(success_latencies)) if success_latencies else 0
    completed_p95_latency_ms = (
        success_latencies[min(len(success_latencies) - 1, int(len(success_latencies) * 0.95))]
        if success_latencies
        else 0
    )
    timeout_count = sum(1 for r in requests_rows if r.status in ("timeout", "unresolved"))

    # Organization & participant budget accounts scoped to org's active pool
    org = db.get(Organization, org_id)
    pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
    org_acct = (
        db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "organization",
                BudgetAccount.scope_id == org.id,
                BudgetAccount.pool == pool,
            )
        )
        if org
        else None
    )
    org_allocated = org_acct.allocated_micros if org_acct else 0
    org_consumed = org_acct.consumed_micros if org_acct else 0
    org_reserved = org_acct.reserved_micros if org_acct else 0
    org_remaining = available_micros(org_acct) if org_acct else 0
    utilization_pct = (
        round(((org_consumed + org_reserved) / org_allocated) * 100, 2)
        if org_allocated > 0
        else 0.0
    )

    p_ids = [p.id for p in participants]
    total_allocated_participants = (
        int(
            db.scalar(
                select(func.coalesce(func.sum(BudgetAccount.allocated_micros), 0)).where(
                    BudgetAccount.scope_type == "participant",
                    BudgetAccount.scope_id.in_(p_ids) if p_ids else False,
                    BudgetAccount.pool == pool,
                )
            )
            or 0
        )
        if p_ids
        else 0
    )

    # Chart 1, 2, 3: Time series (daily)
    daily_buckets: dict[str, dict] = {}
    model_buckets: dict[str, dict] = {}
    participant_spend: dict[int, dict] = {}
    status_counts: dict[str, int] = {}

    for r in requests_rows:
        day = r.created_at.strftime("%Y-%m-%d")
        d = daily_buckets.setdefault(
            day,
            {
                "date": day,
                "requests": 0,
                "success": 0,
                "failed": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_micros": 0,
            },
        )
        d["requests"] += 1
        if r.status == "success":
            d["success"] += 1
        else:
            d["failed"] += 1
        d["input_tokens"] += r.input_tokens or 0
        d["output_tokens"] += r.output_tokens or 0
        d["cost_micros"] += r.estimated_cost_micros or 0

        m = model_buckets.setdefault(
            r.model_id, {"model": r.model_id, "requests": 0, "tokens": 0, "cost_micros": 0}
        )
        m["requests"] += 1
        m["tokens"] += (r.input_tokens or 0) + (r.output_tokens or 0)
        m["cost_micros"] += r.estimated_cost_micros or 0

        ps = participant_spend.setdefault(
            r.participant_id,
            {"participant_id": r.participant_id, "requests": 0, "tokens": 0, "cost_micros": 0},
        )
        ps["requests"] += 1
        ps["tokens"] += (r.input_tokens or 0) + (r.output_tokens or 0)
        ps["cost_micros"] += r.estimated_cost_micros or 0

        status_counts[r.status] = status_counts.get(r.status, 0) + 1

    time_series = [
        {**v, "cost_usd": float(micros_to_usd_str(v["cost_micros"]) or "0")}
        for v in daily_buckets.values()
    ]
    model_distribution = [
        {**v, "cost_usd": float(micros_to_usd_str(v["cost_micros"]) or "0")}
        for v in sorted(model_buckets.values(), key=lambda x: x["requests"], reverse=True)
    ]

    # Chart 5: Budget consumption by program (respects program_id filter and pool)
    prog_q = select(Program).where(Program.organization_id == org_id).order_by(Program.id.asc())
    if program_id is not None:
        prog_q = prog_q.where(Program.id == program_id)
    programs = db.scalars(prog_q).all()
    budget_consumption = []
    for prog in programs:
        pa = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "program",
                BudgetAccount.scope_id == prog.id,
                BudgetAccount.pool == pool,
            )
        )
        if pa:
            budget_consumption.append(
                {
                    "program_id": prog.id,
                    "program": prog.name,
                    "allocated_usd": float(micros_to_usd_str(pa.allocated_micros) or "0"),
                    "consumed_usd": float(micros_to_usd_str(pa.consumed_micros) or "0"),
                    "reserved_usd": float(micros_to_usd_str(pa.reserved_micros) or "0"),
                    "available_usd": float(micros_to_usd_str(available_micros(pa)) or "0"),
                }
            )

    # Chart 6: Top consumers
    top_ids = [
        x["participant_id"]
        for x in sorted(participant_spend.values(), key=lambda v: v["cost_micros"], reverse=True)[:8]
    ]
    user_names: dict[int, str] = {}
    if top_ids:
        rows_u = db.execute(
            select(ParticipantProfile.id, User.name)
            .join(User, User.id == ParticipantProfile.user_id)
            .where(ParticipantProfile.id.in_(top_ids))
        ).all()
        user_names = {pid: uname for pid, uname in rows_u}

    top_consumers = [
        {
            "participant_id": pid,
            "name": user_names.get(pid, f"Participant #{pid}"),
            "requests": participant_spend[pid]["requests"],
            "tokens": participant_spend[pid]["tokens"],
            "cost_usd": float(micros_to_usd_str(participant_spend[pid]["cost_micros"]) or "0"),
        }
        for pid in top_ids
    ]

    # Chart 7 & 8: Status & participant activity
    status_distribution = [{"status": k, "count": v} for k, v in status_counts.items()]
    activity_counts: dict[str, int] = {}
    for p in participants:
        activity_counts[p.status] = activity_counts.get(p.status, 0) + 1
    participant_activity = [{"status": k, "count": v} for k, v in activity_counts.items()]

    # Transparent rule-based warnings
    warnings: list[dict] = []
    unresolved_count = int(
        db.scalar(
            select(func.count(BudgetReservation.id)).where(
                BudgetReservation.organization_id == org_id,
                BudgetReservation.status == "unresolved",
            )
        )
        or 0
    )
    if unresolved_count > 0:
        warnings.append(
            {
                "severity": "critical",
                "code": "unresolved_accounting",
                "title": f"{unresolved_count} unresolved accounting entries",
                "description": "Requests with uncertain provider outcomes or missing usage require admin review.",
            }
        )

    if total_requests >= 10 and (failed_requests / total_requests) >= 0.2:
        warnings.append(
            {
                "severity": "warning",
                "code": "high_failure_rate",
                "title": f"High request failure rate ({round((failed_requests / total_requests) * 100, 1)}%)",
                "description": "Review Request Logs for rate limits, exhausted budgets, or key rejections.",
            }
        )

    for prog in programs:
        ends = ensure_utc(prog.ends_at)
        if prog.status == "active" and ends and now < ends <= (now + timedelta(hours=48)):
            warnings.append(
                {
                    "severity": "info",
                    "code": "program_expiring_soon",
                    "title": f"Program '{prog.name}' expires within 48 hours",
                    "description": f"Scheduled end: {ends.strftime('%b %d, %Y %H:%M UTC')}",
                }
            )

    near_exhausted = 0
    if p_ids:
        p_accts = db.scalars(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant",
                BudgetAccount.scope_id.in_(p_ids),
                BudgetAccount.pool == pool,
                BudgetAccount.allocated_micros > 0,
            )
        ).all()
        for a in p_accts:
            if (a.consumed_micros + a.reserved_micros) >= int(a.allocated_micros * 0.85):
                near_exhausted += 1
    if near_exhausted > 0:
        warnings.append(
            {
                "severity": "warning",
                "code": "near_exhausted_participants",
                "title": f"{near_exhausted} participant(s) above 85% budget utilization",
                "description": "Consider topping up credits or reviewing consumption.",
            }
        )

    settings = get_settings()
    return {
        "operating_mode": settings.operating_mode,
        "is_demo_mode": settings.is_demo_mode,
        "organization_is_demo": bool(org.is_demo) if org else False,
        "organization_operating_mode": org.operating_mode if org else "simulated",
        "budget_pool": pool,
        "kpis": {
            "total_participants": total_participants,
            "active_participants": active_participants,
            "active_api_keys": active_keys,
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "failed_requests": failed_requests,
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_estimated_cost_micros": total_cost_micros,
            "total_estimated_cost_usd": micros_to_usd_str(total_cost_micros),
            "total_allocated_participant_micros": total_allocated_participants,
            "total_allocated_participant_usd": micros_to_usd_str(total_allocated_participants),
            "remaining_org_budget_micros": org_remaining,
            "remaining_org_budget_usd": micros_to_usd_str(org_remaining),
            "outstanding_reserved_micros": org_reserved,
            "outstanding_reserved_usd": micros_to_usd_str(org_reserved),
            "budget_utilization_pct": utilization_pct,
            "avg_latency_ms": avg_latency_ms,
            "p95_latency_ms": p95_latency_ms,
            "completed_avg_latency_ms": completed_avg_latency_ms,
            "completed_p95_latency_ms": completed_p95_latency_ms,
            "timeout_count": timeout_count,
            "latency_sample_count": len(latencies),
            "completed_latency_sample_count": len(success_latencies),
        },
        "charts": {
            "requests_over_time": time_series,
            "tokens_over_time": time_series,
            "cost_over_time": time_series,
            "model_distribution": model_distribution,
            "budget_consumption": budget_consumption,
            "top_consumers": top_consumers,
            "status_distribution": status_distribution,
            "participant_activity": participant_activity,
        },
        "warnings": warnings,
    }


@router.post("/budget-simulator")
def simulate_hackathon_budget(
    payload: BudgetSimulatorRequest,
    _auth: AuthContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    pricing = db.scalar(
        select(ModelPricingVersion)
        .where(
            ModelPricingVersion.model_id == payload.model_id,
            ModelPricingVersion.is_active == True,  # noqa: E712
        )
        .order_by(ModelPricingVersion.version.desc())
    )
    if pricing is None:
        return {"error": f"No active pricing found for model '{payload.model_id}'."}

    total_budget = Decimal(str(payload.total_budget_usd))
    participants = Decimal(payload.participant_count)
    days = Decimal(payload.duration_days)
    reqs_per_p = Decimal(payload.requests_per_participant)

    input_cost_per_req = (
        Decimal(payload.avg_input_tokens) * Decimal(pricing.input_cost_per_million_micros)
    ) / Decimal("1000000000000")
    output_cost_per_req = (
        Decimal(payload.avg_output_tokens) * Decimal(pricing.output_cost_per_million_micros)
    ) / Decimal("1000000000000")
    cost_per_request = input_cost_per_req + output_cost_per_req
    if not pricing.is_verified or cost_per_request <= 0:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Pricing for '{payload.model_id}' is unverified ($0.00). "
                "Configure verified model pricing before running a budget simulation."
            ),
        )

    total_requests = participants * reqs_per_p
    estimated_total_spend = cost_per_request * total_requests
    suggested_per_participant = total_budget / participants
    supported_requests = int(total_budget / cost_per_request)
    daily_burn = estimated_total_spend / days
    surplus_or_shortfall = total_budget - estimated_total_spend

    return {
        "model_id": payload.model_id,
        "pricing_source": pricing.pricing_source,
        "is_verified_pricing": pricing.is_verified,
        "cost_per_request_usd": f"{cost_per_request:.6f}",
        "suggested_participant_allocation_usd": f"{suggested_per_participant:.2f}",
        "estimated_total_spending_usd": f"{estimated_total_spend:.2f}",
        "estimated_requests_supported": supported_requests,
        "estimated_daily_burn_rate_usd": f"{daily_burn:.2f}",
        "budget_surplus_or_shortfall_usd": f"{surplus_or_shortfall:.2f}",
        "is_sufficient": surplus_or_shortfall >= 0,
        "assumptions": [
            f"Average {payload.avg_input_tokens} input + {payload.avg_output_tokens} output tokens per request",
            f"Equal distribution across {payload.participant_count} participants over {payload.duration_days} day(s)",
            "Excludes cached-token discounts and reasoning-token surcharges unless configured",
        ],
    }
