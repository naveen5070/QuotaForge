"""Provider-agnostic request, response, usage, and error abstractions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True)
class NormalizedChatRequest:
    request_id: str
    model_id: str
    messages: list[ChatMessage]
    max_tokens: int
    temperature: float


@dataclass(frozen=True)
class NormalizedUsage:
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int | None = None
    usage_metadata_available: bool = True


@dataclass(frozen=True)
class NormalizedChatResponse:
    request_id: str
    model_id: str
    provider: str
    content: str
    finish_reason: str
    usage: NormalizedUsage
    latency_ms: int
    is_simulated: bool
    raw_provider_id: str = ""
    warnings: list[str] = field(default_factory=list)


class ProviderError(Exception):
    """Base exception for upstream provider failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        http_status: int = 502,
        uncertain_outcome: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.uncertain_outcome = uncertain_outcome


class BaseProvider(ABC):
    """Abstract base class for all LLM provider adapters."""

    provider_name: str

    @abstractmethod
    def estimate_input_tokens(self, messages: list[ChatMessage]) -> int:
        """Estimate input token count conservatively for pre-flight budget reservation."""

    @abstractmethod
    async def generate_chat_completion(
        self, request: NormalizedChatRequest
    ) -> NormalizedChatResponse:
        """Execute a chat completion request against the provider."""
