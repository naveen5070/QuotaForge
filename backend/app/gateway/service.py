"""Core LLM Gateway request lifecycle."""

from __future__ import annotations

import time
import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting.ledger import (
    InsufficientBudgetError,
    available_micros,
    get_or_create_budget_account,
    mark_reservation_unresolved,
    release_reservation,
    reserve_budget_atomic,
    settle_reservation,
)
from app.accounting.pricing import calculate_actual_cost_micros, estimate_reservation_micros
from app.core.config import get_settings
from app.core.time import ensure_utc, utcnow
from app.gateway.rate_limiter import (
    RateLimitBackendUnavailableError,
    RateLimitCheck,
    RateLimitExceededError,
    rate_limiter,
)
from app.models import (
    ApiKey,
    BudgetAccount,
    GatewayRequest,
    ModelCatalog,
    ModelPricingVersion,
    Organization,
    OrganizationModelOverride,
    ParticipantProfile,
    Program,
    ProviderCredential,
    User,
)
from app.providers.base import ChatMessage, NormalizedChatRequest, ProviderError
from app.providers.registry import get_provider
from app.schemas.gateway import (
    ChatChoice,
    ChatChoiceMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    GatewayUsageSchema,
    QuotaForgeMetadata,
)
from app.security.encryption import decrypt_provider_secret
from app.security.tokens import hash_api_key
from app.services.audit import record_audit_event


def micros_to_usd_str(micros: int | None) -> str | None:
    if micros is None:
        return None
    val = (Decimal(micros) / Decimal("1000000")).quantize(Decimal("0.000001"))
    return f"{val:.6f}"


def _record_rejected_request(
    db: Session,
    *,
    request_id: str,
    organization_id: int,
    program_id: int,
    participant_id: int,
    api_key_id: int | None,
    provider: str,
    model_id: str,
    http_status: int,
    error_code: str,
    error_message: str,
    is_simulated: bool,
) -> None:
    db.add(
        GatewayRequest(
            request_id=request_id,
            organization_id=organization_id,
            program_id=program_id,
            participant_id=participant_id,
            api_key_id=api_key_id,
            provider=provider,
            model_id=model_id,
            status="rejected",
            http_status=http_status,
            error_code=error_code,
            error_message=error_message[:250],
            latency_ms=0,
            is_simulated=is_simulated,
            accounting_state="none",
            usage_metadata_available=False,
        )
    )
    db.commit()


def _raise_gateway_error(http_status: int, code: str, message: str, request_id: str, headers: dict[str, str] | None = None) -> None:
    raise HTTPException(
        status_code=http_status,
        detail={"error": {"code": code, "message": message, "request_id": request_id}},
        headers=headers,
    )


async def execute_gateway_chat(
    db: Session,
    *,
    raw_api_key: str,
    payload: ChatCompletionRequest,
    idempotency_key: str | None = None,
) -> ChatCompletionResponse:
    """Execute the complete 20-step LLM gateway request lifecycle."""
    settings = get_settings()
    request_id = f"req_{uuid.uuid4().hex}"
    now = utcnow()

    if payload.stream:
        _raise_gateway_error(
            status.HTTP_400_BAD_REQUEST,
            "streaming_not_supported",
            "Streaming is disabled; submit non-streaming requests (stream=false).",
            request_id,
        )

    # 2. Authenticate participant API key
    key_hash = hash_api_key(raw_api_key)
    api_key = db.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))
    if api_key is None:
        _raise_gateway_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_api_key",
            "The provided API key is invalid.",
            request_id,
        )

    # 3. Identify participant, user, and program
    participant = db.get(ParticipantProfile, api_key.participant_id)
    if participant is None:
        _raise_gateway_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_participant",
            "Participant account not found.",
            request_id,
        )
    user = db.get(User, participant.user_id)
    program = db.get(Program, participant.program_id)
    org = db.get(Organization, participant.organization_id)
    if user is None or program is None or org is None:
        _raise_gateway_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_account_context",
            "Account or program context is missing.",
            request_id,
        )

    org_is_simulated = org.is_demo or org.operating_mode == "simulated"
    is_sim = settings.is_demo_mode or org_is_simulated

    # 5. Check account status & expiry
    p_expires = ensure_utc(participant.expires_at)
    if not user.is_active or participant.status != "active" or (p_expires is not None and p_expires <= now):
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=settings.operating_mode,
            model_id=payload.model,
            http_status=status.HTTP_403_FORBIDDEN,
            error_code="participant_inactive",
            error_message="Participant account is suspended, revoked, or expired.",
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_403_FORBIDDEN,
            "participant_inactive",
            "Participant account is suspended, revoked, or expired.",
            request_id,
        )

    # 6. Check API key status & expiry
    k_expires = ensure_utc(api_key.expires_at)
    if api_key.status != "active" or (k_expires is not None and k_expires <= now):
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=settings.operating_mode,
            model_id=payload.model,
            http_status=status.HTTP_401_UNAUTHORIZED,
            error_code="api_key_inactive",
            error_message="API key has been revoked or expired.",
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_401_UNAUTHORIZED,
            "api_key_inactive",
            "API key has been revoked or expired.",
            request_id,
        )

    # 7. Check program status & schedule (enforces expiry even without scheduler)
    prog_start = ensure_utc(program.starts_at) or now
    prog_end = ensure_utc(program.ends_at) or now
    if program.status != "active" or now < prog_start or now >= prog_end:
        code = "program_expired" if now >= prog_end or program.status == "expired" else "program_paused"
        msg = (
            "Program has expired and no longer accepts billable requests."
            if code == "program_expired"
            else "Program is currently paused or not yet active."
        )
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=settings.operating_mode,
            model_id=payload.model,
            http_status=status.HTTP_403_FORBIDDEN,
            error_code=code,
            error_message=msg,
            is_simulated=is_sim,
        )
        _raise_gateway_error(status.HTTP_403_FORBIDDEN, code, msg, request_id)

    # 8. Check model existence, org-scoped overrides, operating mode separation, and permissions
    model = db.scalar(select(ModelCatalog).where(ModelCatalog.model_id == payload.model))
    org_override = db.scalar(
        select(OrganizationModelOverride).where(
            OrganizationModelOverride.organization_id == participant.organization_id,
            OrganizationModelOverride.model_id == payload.model,
        )
    )
    eff_enabled = bool(model and model.is_enabled and (org_override is None or org_override.is_enabled is not False))
    if model is None or not eff_enabled:
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider="demo" if org_is_simulated else "gemini",
            model_id=payload.model,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_code="model_not_found",
            error_message=f"Model '{payload.model}' is not available.",
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_400_BAD_REQUEST,
            "model_not_found",
            f"Model '{payload.model}' is not available.",
            request_id,
        )

    if org_is_simulated and model.provider != "demo":
        _raise_gateway_error(
            status.HTTP_400_BAD_REQUEST,
            "model_mode_mismatch",
            f"Model '{payload.model}' requires LIVE provider mode; this organization is in simulated mode.",
            request_id,
        )
    if not org_is_simulated and model.provider == "demo":
        _raise_gateway_error(
            status.HTTP_400_BAD_REQUEST,
            "model_mode_mismatch",
            f"Simulated model '{payload.model}' cannot be used by an organization in LIVE mode.",
            request_id,
        )

    if payload.model not in (program.allowed_models_json or []):
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=model.provider,
            model_id=payload.model,
            http_status=status.HTTP_403_FORBIDDEN,
            error_code="model_not_allowed_for_program",
            error_message=f"Model '{payload.model}' is not permitted in program '{program.name}'.",
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_403_FORBIDDEN,
            "model_not_allowed_for_program",
            f"Model '{payload.model}' is not permitted in program '{program.name}'.",
            request_id,
        )

    if api_key.allowed_models_json is not None and payload.model not in api_key.allowed_models_json:
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=model.provider,
            model_id=payload.model,
            http_status=status.HTTP_403_FORBIDDEN,
            error_code="model_not_allowed_for_key",
            error_message=f"API key is not permitted to use model '{payload.model}'.",
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_403_FORBIDDEN,
            "model_not_allowed_for_key",
            f"API key is not permitted to use model '{payload.model}'.",
            request_id,
        )

    pricing = db.scalar(
        select(ModelPricingVersion)
        .where(ModelPricingVersion.model_id == model.model_id, ModelPricingVersion.is_active == True)  # noqa: E712
        .order_by(ModelPricingVersion.version.desc())
    )
    if pricing is None:
        _raise_gateway_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "pricing_unavailable",
            f"No active pricing version configured for '{model.model_id}'.",
            request_id,
        )
    # Apply organization-specific pricing override without mutating global ModelPricingVersion
    effective_pricing = pricing
    if org_override is not None and (
        org_override.input_cost_per_million_micros is not None
        or org_override.output_cost_per_million_micros is not None
    ):
        effective_pricing = ModelPricingVersion(
            id=pricing.id,
            model_id=pricing.model_id,
            version=pricing.version,
            provider=pricing.provider,
            input_cost_per_million_micros=(
                org_override.input_cost_per_million_micros
                if org_override.input_cost_per_million_micros is not None
                else pricing.input_cost_per_million_micros
            ),
            output_cost_per_million_micros=(
                org_override.output_cost_per_million_micros
                if org_override.output_cost_per_million_micros is not None
                else pricing.output_cost_per_million_micros
            ),
            cached_input_cost_per_million_micros=(
                org_override.cached_input_cost_per_million_micros
                if org_override.cached_input_cost_per_million_micros is not None
                else pricing.cached_input_cost_per_million_micros
            ),
            reasoning_cost_per_million_micros=(
                org_override.reasoning_cost_per_million_micros
                if org_override.reasoning_cost_per_million_micros is not None
                else pricing.reasoning_cost_per_million_micros
            ),
            currency=pricing.currency,
            pricing_source=org_override.pricing_source or pricing.pricing_source,
            is_verified=(
                org_override.is_verified
                if org_override.is_verified is not None
                else pricing.is_verified
            ),
            is_active=True,
        )
    if not org_is_simulated and not effective_pricing.is_verified:
        _raise_gateway_error(
            status.HTTP_403_FORBIDDEN,
            "unverified_live_pricing",
            f"Live model '{model.model_id}' is disabled for strict monetary mode until pricing is verified.",
            request_id,
        )
    budget_pool = "simulated" if org_is_simulated else "live"

    # 9. Enforce request size & token limits
    total_chars = sum(len(m.content) for m in payload.messages)
    if total_chars > settings.max_prompt_chars:
        _raise_gateway_error(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "prompt_too_large",
            f"Total prompt characters ({total_chars}) exceed limit ({settings.max_prompt_chars}).",
            request_id,
        )
    if payload.max_tokens > program.max_output_tokens:
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=model.provider,
            model_id=payload.model,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_code="max_tokens_exceeded",
            error_message=f"max_tokens ({payload.max_tokens}) exceeds program limit ({program.max_output_tokens}).",
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_400_BAD_REQUEST,
            "max_tokens_exceeded",
            f"max_tokens ({payload.max_tokens}) exceeds program limit ({program.max_output_tokens}).",
            request_id,
        )

    # Check idempotent replay before rate limiting / reserving
    if idempotency_key:
        existing_req = db.scalar(
            select(GatewayRequest).where(
                GatewayRequest.participant_id == participant.id,
                GatewayRequest.idempotency_key == idempotency_key,
                GatewayRequest.status == "success",
            )
        )
        if existing_req is not None:
            p_acct = get_or_create_budget_account(db, "participant", participant.id, pool=budget_pool)
            avail = available_micros(p_acct)
            return ChatCompletionResponse(
                id=existing_req.request_id,
                created=int(time.time()),
                model=existing_req.model_id,
                choices=[
                    ChatChoice(
                        message=ChatChoiceMessage(
                            content="[IDEMPOTENT REPLAY] Request already settled; cached metadata returned."
                        ),
                        finish_reason="stop",
                    )
                ],
                usage=GatewayUsageSchema(
                    prompt_tokens=existing_req.input_tokens,
                    completion_tokens=existing_req.output_tokens,
                    total_tokens=existing_req.total_tokens,
                    cached_tokens=existing_req.cached_tokens or 0,
                    reasoning_tokens=existing_req.reasoning_tokens or 0,
                    usage_metadata_available=existing_req.usage_metadata_available,
                ),
                quotaforge=QuotaForgeMetadata(
                    request_id=existing_req.request_id,
                    provider=existing_req.provider,
                    is_simulated=existing_req.is_simulated,
                    accounting_state=existing_req.accounting_state,
                    estimated_cost_micros=existing_req.estimated_cost_micros,
                    estimated_cost_usd=micros_to_usd_str(existing_req.estimated_cost_micros),
                    remaining_balance_micros=avail,
                    remaining_balance_usd=micros_to_usd_str(avail) or "0.000000",
                    latency_ms=existing_req.latency_ms,
                    pricing_version_id=existing_req.pricing_version_id,
                ),
            )

    # 10. Rate limiting
    provider = get_provider(model.provider)
    norm_messages = [ChatMessage(role=m.role, content=m.content) for m in payload.messages]
    est_input_tokens = provider.estimate_input_tokens(norm_messages)
    est_total_tokens = est_input_tokens + payload.max_tokens

    rl_checks = [
        RateLimitCheck(
            key=f"prog:{program.id}:rpm",
            limit=program.rpm_limit,
            weight=1,
            limit_type="program_rpm",
        ),
        RateLimitCheck(
            key=f"prog:{program.id}:tpm",
            limit=program.tpm_limit,
            weight=est_total_tokens,
            limit_type="program_tpm",
        ),
    ]
    if api_key.rpm_limit:
        rl_checks.append(
            RateLimitCheck(
                key=f"key:{api_key.id}:rpm",
                limit=api_key.rpm_limit,
                weight=1,
                limit_type="key_rpm",
            )
        )

    concurrency_key = f"part:{participant.id}:conc"
    try:
        rate_limiter.acquire_concurrency(concurrency_key, limit=10)
        rate_limiter.check_and_consume(rl_checks)
    except RateLimitExceededError as exc:
        rate_limiter.release_concurrency(concurrency_key)
        _record_rejected_request(
            db,
            request_id=request_id,
            organization_id=participant.organization_id,
            program_id=program.id,
            participant_id=participant.id,
            api_key_id=api_key.id,
            provider=model.provider,
            model_id=payload.model,
            http_status=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="rate_limit_exceeded",
            error_message=str(exc),
            is_simulated=is_sim,
        )
        _raise_gateway_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "rate_limit_exceeded",
            str(exc),
            request_id,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
    except RateLimitBackendUnavailableError as exc:
        rate_limiter.release_concurrency(concurrency_key)
        _raise_gateway_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "rate_limiter_unavailable",
            str(exc),
            request_id,
        )

    try:
        # QF-P1-12: Pre-flight live provider & credential checks BEFORE reserving budget
        api_key_override: str | None = None
        if model.provider == "gemini":
            if org is None or org.is_demo:
                _raise_gateway_error(
                    status.HTTP_403_FORBIDDEN,
                    "demo_org_live_blocked",
                    "Demo organizations cannot invoke live providers.",
                    request_id,
                )
            cred = db.scalar(
                select(ProviderCredential).where(
                    ProviderCredential.organization_id == org.id,
                    ProviderCredential.provider == "gemini",
                )
            )
            if cred is None and not settings.allow_host_gemini_key_fallback:
                _raise_gateway_error(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "provider_not_configured",
                    "Live Gemini provider credentials are not configured for this organization. "
                    "Add a Gemini API key in Organization Settings.",
                    request_id,
                )
            if cred is not None:
                try:
                    api_key_override = decrypt_provider_secret(cred.encrypted_api_key)
                except Exception:
                    _raise_gateway_error(
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        "provider_credential_error",
                        "Stored provider credential could not be decrypted. Please re-save your Gemini API key in Settings.",
                        request_id,
                    )

        # 11 & 12. Estimate & reserve budget atomically BEFORE provider call
        # (also enforces program UTC daily cap transactionally under lock)
        reserve_micros = estimate_reservation_micros(
            estimated_input_tokens=est_input_tokens,
            max_output_tokens=payload.max_tokens,
            model=model,
            pricing=effective_pricing,
        )
        try:
            res_result = reserve_budget_atomic(
                db,
                request_id=request_id,
                idempotency_key=idempotency_key,
                organization_id=participant.organization_id,
                program_id=program.id,
                participant_id=participant.id,
                pricing_version_id=pricing.id,
                amount_micros=reserve_micros,
                model_id=model.model_id,
                program_max_daily_cost_micros=program.max_daily_cost_micros,
                pool=budget_pool,
            )
        except InsufficientBudgetError as exc:
            err_code = (
                "program_daily_limit_reached"
                if exc.scope == "program_daily"
                else f"insufficient_{exc.scope}_budget"
            )
            _record_rejected_request(
                db,
                request_id=request_id,
                organization_id=participant.organization_id,
                program_id=program.id,
                participant_id=participant.id,
                api_key_id=api_key.id,
                provider=model.provider,
                model_id=payload.model,
                http_status=status.HTTP_402_PAYMENT_REQUIRED,
                error_code=err_code,
                error_message=str(exc),
                is_simulated=is_sim,
            )
            _raise_gateway_error(
                status.HTTP_402_PAYMENT_REQUIRED,
                err_code,
                str(exc),
                request_id,
            )

        # 13-15. Forward request to provider (NO open DB transaction during network call)
        norm_req = NormalizedChatRequest(
            request_id=request_id,
            model_id=model.model_id,
            messages=norm_messages,
            max_tokens=payload.max_tokens,
            temperature=payload.temperature,
        )

        try:
            if model.provider == "gemini":
                provider_resp = await provider.generate_chat_completion(
                    norm_req, api_key_override=api_key_override
                )
            else:
                provider_resp = await provider.generate_chat_completion(norm_req)
        except ProviderError as exc:
            if exc.uncertain_outcome:
                mark_reservation_unresolved(
                    db,
                    request_id=res_result.reservation.request_id,
                    model_id=model.model_id,
                    reason=exc.code,
                )
                acct_state = "unresolved"
                req_status = "timeout" if exc.code == "provider_timeout" else "unresolved"
            else:
                release_reservation(
                    db,
                    request_id=res_result.reservation.request_id,
                    model_id=model.model_id,
                    reason=exc.code,
                )
                acct_state = "released"
                req_status = "provider_error"

            db.add(
                GatewayRequest(
                    request_id=request_id,
                    idempotency_key=idempotency_key,
                    organization_id=participant.organization_id,
                    program_id=program.id,
                    participant_id=participant.id,
                    api_key_id=api_key.id,
                    provider=model.provider,
                    model_id=model.model_id,
                    pricing_version_id=pricing.id,
                    status=req_status,
                    http_status=exc.http_status,
                    error_code=exc.code,
                    error_message=str(exc)[:250],
                    reserved_cost_micros=reserve_micros,
                    latency_ms=0,
                    is_simulated=is_sim,
                    accounting_state=acct_state,
                    usage_metadata_available=False,
                )
            )
            db.commit()
            _raise_gateway_error(exc.http_status, exc.code, str(exc), request_id)
        except Exception:
            mark_reservation_unresolved(
                db,
                request_id=res_result.reservation.request_id,
                model_id=model.model_id,
                reason="unexpected_gateway_error",
            )
            db.add(
                GatewayRequest(
                    request_id=request_id,
                    idempotency_key=idempotency_key,
                    organization_id=participant.organization_id,
                    program_id=program.id,
                    participant_id=participant.id,
                    api_key_id=api_key.id,
                    provider=model.provider,
                    model_id=model.model_id,
                    pricing_version_id=pricing.id,
                    status="unresolved",
                    http_status=status.HTTP_502_BAD_GATEWAY,
                    error_code="unexpected_provider_error",
                    error_message="An unexpected error occurred while calling the provider.",
                    reserved_cost_micros=reserve_micros,
                    latency_ms=0,
                    is_simulated=is_sim,
                    accounting_state="unresolved",
                    usage_metadata_available=False,
                )
            )
            db.commit()
            _raise_gateway_error(
                status.HTTP_502_BAD_GATEWAY,
                "unexpected_provider_error",
                "An unexpected error occurred while calling the provider.",
                request_id,
            )

        # 16-18. Reconcile usage & settle reservation
        breakdown = calculate_actual_cost_micros(provider_resp.usage, effective_pricing)
        if breakdown is not None:
            actual_cost = breakdown.total_cost_micros
            if actual_cost > reserve_micros:
                record_audit_event(
                    db,
                    organization_id=participant.organization_id,
                    actor_user_id=participant.user_id,
                    actor_role="system",
                    action="accounting.overage_detected",
                    target_type="request",
                    target_id=request_id,
                    metadata={
                        "reserved_micros": reserve_micros,
                        "actual_cost_micros": actual_cost,
                        "overage_micros": actual_cost - reserve_micros,
                        "model_id": model.model_id,
                    },
                )
            settle_reservation(
                db,
                request_id=res_result.reservation.request_id,
                actual_cost_micros=actual_cost,
                model_id=model.model_id,
            )
            acct_state = "settled"
            req_status = "success"
        else:
            actual_cost = None
            mark_reservation_unresolved(
                db,
                request_id=res_result.reservation.request_id,
                model_id=model.model_id,
                reason="missing_provider_usage_metadata",
            )
            acct_state = "unresolved"
            req_status = "success"

        # 19. Persist gateway request & update last-used timestamps
        api_key.last_used_at = utcnow()
        participant.last_activity_at = utcnow()
        db.add(
            GatewayRequest(
                request_id=request_id,
                idempotency_key=idempotency_key,
                organization_id=participant.organization_id,
                program_id=program.id,
                participant_id=participant.id,
                api_key_id=api_key.id,
                provider=provider_resp.provider,
                model_id=model.model_id,
                pricing_version_id=pricing.id,
                status=req_status,
                http_status=200,
                input_tokens=provider_resp.usage.input_tokens,
                output_tokens=provider_resp.usage.output_tokens,
                cached_tokens=provider_resp.usage.cached_tokens,
                reasoning_tokens=provider_resp.usage.reasoning_tokens,
                total_tokens=provider_resp.usage.total_tokens,
                estimated_cost_micros=actual_cost,
                reserved_cost_micros=reserve_micros,
                latency_ms=provider_resp.latency_ms,
                is_simulated=provider_resp.is_simulated,
                accounting_state=acct_state,
                usage_metadata_available=provider_resp.usage.usage_metadata_available,
            )
        )
        db.commit()

        p_acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant",
                BudgetAccount.scope_id == participant.id,
                BudgetAccount.pool == budget_pool,
            )
        )
        rem_micros = available_micros(p_acct) if p_acct else 0

        # 20. Return normalized response
        return ChatCompletionResponse(
            id=request_id,
            created=int(time.time()),
            model=model.model_id,
            choices=[
                ChatChoice(
                    index=0,
                    message=ChatChoiceMessage(content=provider_resp.content),
                    finish_reason=provider_resp.finish_reason,
                )
            ],
            usage=GatewayUsageSchema(
                prompt_tokens=provider_resp.usage.input_tokens,
                completion_tokens=provider_resp.usage.output_tokens,
                total_tokens=provider_resp.usage.total_tokens,
                cached_tokens=provider_resp.usage.cached_tokens,
                reasoning_tokens=provider_resp.usage.reasoning_tokens,
                usage_metadata_available=provider_resp.usage.usage_metadata_available,
            ),
            quotaforge=QuotaForgeMetadata(
                request_id=request_id,
                provider=provider_resp.provider,
                is_simulated=provider_resp.is_simulated,
                accounting_state=acct_state,
                estimated_cost_micros=actual_cost,
                estimated_cost_usd=micros_to_usd_str(actual_cost),
                remaining_balance_micros=rem_micros,
                remaining_balance_usd=micros_to_usd_str(rem_micros) or "0.000000",
                latency_ms=provider_resp.latency_ms,
                pricing_version_id=pricing.id,
            ),
        )
    finally:
        rate_limiter.release_concurrency(concurrency_key)
