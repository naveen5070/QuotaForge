"""Google Gemini API provider adapter for Live Mode."""

from __future__ import annotations

import math
import time
from typing import Any

import httpx

from app.core.config import get_settings
from app.providers.base import (
    BaseProvider,
    ChatMessage,
    NormalizedChatRequest,
    NormalizedChatResponse,
    NormalizedUsage,
    ProviderError,
)


class GeminiProvider(BaseProvider):
    """Official Gemini REST API adapter (generativelanguage.googleapis.com)."""

    provider_name = "gemini"

    def estimate_input_tokens(self, messages: list[ChatMessage]) -> int:
        # Conservative pre-flight estimate (2 chars/token + framing overhead);
        # character-based estimates are not guaranteed upper bounds for non-ASCII/dense text,
        # so any post-call overage is recorded explicitly in the accounting ledger and audit log.
        total_chars = sum(len(m.content) + 16 for m in messages)
        return max(32, math.ceil(total_chars / 2.0) + 64)

    def _build_payload(self, request: NormalizedChatRequest) -> dict[str, Any]:
        system_parts: list[dict[str, str]] = []
        contents: list[dict[str, Any]] = []

        for msg in request.messages:
            if msg.role == "system":
                system_parts.append({"text": msg.content})
            else:
                gemini_role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": gemini_role, "parts": [{"text": msg.content}]})

        if not contents:
            contents.append({"role": "user", "parts": [{"text": "Hello"}]})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": request.max_tokens,
                "temperature": request.temperature,
            },
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        return payload

    async def generate_chat_completion(
        self, request: NormalizedChatRequest, *, api_key_override: str | None = None
    ) -> NormalizedChatResponse:
        settings = get_settings()
        api_key = (api_key_override or "").strip()
        if not api_key and settings.allow_host_gemini_key_fallback:
            api_key = settings.gemini_api_key.strip()
        if not api_key:
            raise ProviderError(
                "Live Gemini provider credentials are not configured for this organization. "
                "Add an authorized Gemini API key in Organization Settings before making live requests.",
                code="provider_not_configured",
                http_status=503,
                uncertain_outcome=False,
            )

        url = (
            f"{settings.gemini_api_base_url}/v1beta/models/"
            f"{request.model_id}:generateContent"
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }
        payload = self._build_payload(request)
        started = time.perf_counter()

        try:
            async with httpx.AsyncClient(timeout=settings.gemini_timeout_seconds) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Upstream Gemini provider timed out.",
                code="provider_timeout",
                http_status=504,
                uncertain_outcome=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                "Failed to connect to upstream Gemini provider.",
                code="provider_connection_error",
                http_status=502,
                uncertain_outcome=True,
            ) from exc

        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))

        if resp.status_code == 429:
            raise ProviderError(
                "Upstream provider rate limit exceeded.",
                code="provider_rate_limited",
                http_status=429,
                uncertain_outcome=False,
            )
        if resp.status_code in (401, 403):
            raise ProviderError(
                "Upstream provider rejected server credentials.",
                code="provider_auth_error",
                http_status=502,
                uncertain_outcome=False,
            )
        if resp.status_code >= 400:
            raise ProviderError(
                f"Upstream provider returned HTTP {resp.status_code}.",
                code="provider_bad_response",
                http_status=502,
                uncertain_outcome=resp.status_code >= 500,
            )

        data = resp.json()
        candidates = data.get("candidates") or []
        content_text = ""
        finish_reason = "stop"
        if candidates:
            first = candidates[0]
            parts = (first.get("content") or {}).get("parts") or []
            content_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            raw_finish = (first.get("finishReason") or "STOP").lower()
            finish_reason = "length" if "max_tokens" in raw_finish else "stop"

        usage_meta = data.get("usageMetadata")
        if isinstance(usage_meta, dict) and (
            "promptTokenCount" in usage_meta or "candidatesTokenCount" in usage_meta
        ):
            input_tokens = int(usage_meta.get("promptTokenCount", 0))
            output_tokens = int(usage_meta.get("candidatesTokenCount", 0))
            cached_tokens = int(usage_meta.get("cachedContentTokenCount", 0))
            reasoning_tokens = int(usage_meta.get("thoughtsTokenCount", 0))
            total_tokens = int(
                usage_meta.get(
                    "totalTokenCount",
                    input_tokens + output_tokens + reasoning_tokens,
                )
            )
            usage = NormalizedUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=cached_tokens,
                reasoning_tokens=reasoning_tokens,
                total_tokens=total_tokens,
                usage_metadata_available=True,
            )
        else:
            # Do not fabricate usage when provider metadata is unavailable
            usage = NormalizedUsage(
                input_tokens=None,
                output_tokens=None,
                cached_tokens=0,
                reasoning_tokens=0,
                total_tokens=None,
                usage_metadata_available=False,
            )

        return NormalizedChatResponse(
            request_id=request.request_id,
            model_id=request.model_id,
            provider=self.provider_name,
            content=content_text,
            finish_reason=finish_reason,
            usage=usage,
            latency_ms=elapsed_ms,
            is_simulated=False,
            raw_provider_id=data.get("responseId", ""),
        )
