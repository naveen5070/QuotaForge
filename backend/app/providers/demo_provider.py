"""Deterministic simulated LLM provider for Demo Mode."""

from __future__ import annotations

import asyncio
import hashlib
import math
import os
import time

from app.providers.base import (
    BaseProvider,
    ChatMessage,
    NormalizedChatRequest,
    NormalizedChatResponse,
    NormalizedUsage,
)

_TOPIC_RESPONSES = {
    "rag": (
        "[SIMULATED DEMO RESPONSE] Retrieval-Augmented Generation (RAG) pairs an LLM with an "
        "external knowledge retriever. At query time, relevant chunks are fetched from a vector or "
        "hybrid index and injected into the prompt context, grounding the response in verifiable "
        "documents without retraining model weights."
    ),
    "quota": (
        "[SIMULATED DEMO RESPONSE] QuotaForge enforces pre-flight atomic budget reservations across "
        "organization, program, and participant ledgers before forwarding requests, then reconciles "
        "actual token usage once the provider responds."
    ),
}


class DemoProvider(BaseProvider):
    """Deterministic local provider requiring zero external API keys."""

    provider_name = "demo"

    def estimate_input_tokens(self, messages: list[ChatMessage]) -> int:
        total_chars = sum(len(m.content) + len(m.role) + 8 for m in messages)
        return max(12, math.ceil(total_chars / 3.5))

    async def generate_chat_completion(
        self, request: NormalizedChatRequest
    ) -> NormalizedChatResponse:
        started = time.perf_counter()

        # Optional deterministic test hook to simulate provider delay/error without network
        delay_ms = int(os.getenv("DEMO_PROVIDER_LATENCY_MS", "45"))
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000.0)

        last_user_msg = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                last_user_msg = msg.content.strip()
                break

        lowered = last_user_msg.lower()
        if "retrieval" in lowered or "rag" in lowered:
            base_text = _TOPIC_RESPONSES["rag"]
        elif "quota" in lowered or "budget" in lowered:
            base_text = _TOPIC_RESPONSES["quota"]
        else:
            digest = hashlib.sha256(f"{request.model_id}:{last_user_msg}".encode()).hexdigest()[:8]
            snippet = last_user_msg[:120] + ("..." if len(last_user_msg) > 120 else "")
            base_text = (
                f"[SIMULATED DEMO RESPONSE | {request.model_id} | ref:{digest}] "
                f"Processed your prompt ({len(request.messages)} message(s)): \"{snippet}\". "
                "This deterministic response traversed the full QuotaForge auth, rate-limit, "
                "reservation, and ledger settlement pipeline."
            )

        # Respect max_tokens approximately
        max_chars = max(32, request.max_tokens * 4)
        content = base_text[:max_chars]
        finish_reason = "length" if len(base_text) > max_chars else "stop"

        input_tokens = self.estimate_input_tokens(request.messages)
        output_tokens = max(8, min(request.max_tokens, math.ceil(len(content) / 4)))
        reasoning_tokens = (
            max(16, output_tokens // 2) if request.model_id == "demo-reasoner" else 0
        )
        total_tokens = input_tokens + output_tokens + reasoning_tokens

        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        return NormalizedChatResponse(
            request_id=request.request_id,
            model_id=request.model_id,
            provider=self.provider_name,
            content=content,
            finish_reason=finish_reason,
            usage=NormalizedUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=0,
                reasoning_tokens=reasoning_tokens,
                total_tokens=total_tokens,
                usage_metadata_available=True,
            ),
            latency_ms=elapsed_ms,
            is_simulated=True,
            raw_provider_id=f"sim-{request.request_id[:12]}",
        )
