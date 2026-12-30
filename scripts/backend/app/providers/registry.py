"""Provider registry."""

from __future__ import annotations

from app.providers.base import BaseProvider
from app.providers.demo_provider import DemoProvider
from app.providers.gemini_provider import GeminiProvider

_PROVIDERS: dict[str, BaseProvider] = {
    "demo": DemoProvider(),
    "gemini": GeminiProvider(),
}


def get_provider(provider_name: str) -> BaseProvider:
    provider = _PROVIDERS.get(provider_name)
    if provider is None:
        raise ValueError(f"Unsupported provider: {provider_name}")
    return provider
