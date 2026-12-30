"""Pydantic schemas for the OpenAI-compatible LLM Gateway."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatMessageSchema(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=100000)


class ChatCompletionRequest(BaseModel):
    model: str = Field(min_length=1, max_length=100)
    messages: list[ChatMessageSchema] = Field(min_length=1, max_length=64)
    max_tokens: int = Field(default=256, ge=1, le=32768)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    stream: bool = False


class ChatChoiceMessage(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str


class ChatChoice(BaseModel):
    index: int = 0
    message: ChatChoiceMessage
    finish_reason: str = "stop"


class GatewayUsageSchema(BaseModel):
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    cached_tokens: int = 0
    reasoning_tokens: int = 0
    usage_metadata_available: bool = True


class QuotaForgeMetadata(BaseModel):
    request_id: str
    provider: str
    is_simulated: bool
    accounting_state: str
    estimated_cost_micros: int | None
    estimated_cost_usd: str | None
    remaining_balance_micros: int
    remaining_balance_usd: str
    latency_ms: int
    pricing_version_id: int | None


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[ChatChoice]
    usage: GatewayUsageSchema
    quotaforge: QuotaForgeMetadata
