"""OpenAI-compatible LLM Gateway endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.ledger import available_micros, get_or_create_budget_account
from app.core.time import ensure_utc, utcnow
from app.database.session import get_db
from app.gateway.service import execute_gateway_chat, micros_to_usd_str
from app.models import ApiKey, GatewayRequest, ModelCatalog, Organization, OrganizationModelOverride, ParticipantProfile, Program
from app.schemas.gateway import ChatCompletionRequest, ChatCompletionResponse
from app.security.tokens import hash_api_key

router = APIRouter(tags=["LLM Gateway"])


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "missing_bearer_token", "message": "Missing Authorization: Bearer <API_KEY> header."}},
        )
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "empty_api_key", "message": "API key cannot be empty."}},
        )
    return token


def _resolve_active_key_context(
    db: Session, raw_key: str
) -> tuple[ApiKey, ParticipantProfile, Program]:
    api_key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(raw_key)))
    now = utcnow()
    if api_key is None or api_key.status != "active":
        code = "api_key_paused" if (api_key and api_key.status == "paused") else "invalid_api_key"
        msg = "API key is currently paused by your organizer." if code == "api_key_paused" else "Invalid or revoked API key."
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": code, "message": msg}},
        )
    k_exp = ensure_utc(api_key.expires_at)
    if k_exp is not None and k_exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "api_key_expired", "message": "API key has expired."}},
        )
    participant = db.get(ParticipantProfile, api_key.participant_id)
    program = db.get(Program, api_key.program_id)
    if participant is None or program is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "invalid_context", "message": "Account context not found."}},
        )
    return api_key, participant, program


@router.post("/v1/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    payload: ChatCompletionRequest,
    response: Response,
    authorization: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> ChatCompletionResponse:
    raw_key = _extract_bearer_token(authorization)
    result = await execute_gateway_chat(
        db,
        raw_api_key=raw_key,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    response.headers["x-quotaforge-request-id"] = result.quotaforge.request_id
    return result


@router.get("/v1/models")
def list_gateway_models(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    raw_key = _extract_bearer_token(authorization)
    api_key, _participant, program = _resolve_active_key_context(db, raw_key)
    org = db.get(Organization, program.organization_id)
    use_simulated = org is None or org.is_demo or org.operating_mode == "simulated"

    allowed = set(program.allowed_models_json or [])
    if api_key.allowed_models_json is not None:
        allowed &= set(api_key.allowed_models_json)

    overrides = {
        o.model_id: o
        for o in db.scalars(
            select(OrganizationModelOverride).where(
                OrganizationModelOverride.organization_id == program.organization_id
            )
        ).all()
    }
    models = db.scalars(
        select(ModelCatalog).where(ModelCatalog.is_enabled == True)  # noqa: E712
    ).all()
    data = []
    for m in models:
        ov = overrides.get(m.model_id)
        if ov is not None and ov.is_enabled is False:
            continue
        if m.model_id not in allowed:
            continue
        if use_simulated and m.provider != "demo":
            continue
        if not use_simulated and m.provider == "demo":
            continue
        data.append(
            {
                "id": m.model_id,
                "object": "model",
                "owned_by": f"quotaforge-{m.provider}",
                "provider": m.provider,
                "is_simulated": m.provider == "demo",
            }
        )
    return {"object": "list", "data": data}


@router.get("/v1/balance")
def get_gateway_balance(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    raw_key = _extract_bearer_token(authorization)
    _api_key, participant, program = _resolve_active_key_context(db, raw_key)
    org = db.get(Organization, program.organization_id)
    pool = "simulated" if (org is None or org.is_demo or org.operating_mode == "simulated") else "live"
    acct = get_or_create_budget_account(db, "participant", participant.id, pool=pool)
    avail = available_micros(acct)
    return {
        "participant_id": participant.id,
        "program_id": program.id,
        "program_name": program.name,
        "currency": acct.currency,
        "allocated_micros": acct.allocated_micros,
        "consumed_micros": acct.consumed_micros,
        "reserved_micros": acct.reserved_micros,
        "available_micros": avail,
        "allocated_usd": micros_to_usd_str(acct.allocated_micros),
        "consumed_usd": micros_to_usd_str(acct.consumed_micros),
        "reserved_usd": micros_to_usd_str(acct.reserved_micros),
        "available_usd": micros_to_usd_str(avail),
    }


@router.get("/v1/usage")
def get_gateway_usage(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    raw_key = _extract_bearer_token(authorization)
    _api_key, participant, _program = _resolve_active_key_context(db, raw_key)
    row = db.execute(
        select(
            func.count(GatewayRequest.id),
            func.coalesce(func.sum(GatewayRequest.input_tokens), 0),
            func.coalesce(func.sum(GatewayRequest.output_tokens), 0),
            func.coalesce(func.sum(GatewayRequest.estimated_cost_micros), 0),
        ).where(GatewayRequest.participant_id == participant.id)
    ).one()

    return {
        "participant_id": participant.id,
        "total_requests": int(row[0] or 0),
        "total_input_tokens": int(row[1] or 0),
        "total_output_tokens": int(row[2] or 0),
        "total_estimated_cost_micros": int(row[3] or 0),
        "total_estimated_cost_usd": micros_to_usd_str(int(row[3] or 0)),
    }
