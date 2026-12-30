"""Application configuration for QuotaForge."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

_WEAK_DEFAULT_SECRETS = {
    "demo-only-change-me-in-production-use-random-64-chars",
    "demo-only-api-key-pepper-change-in-production",
    "demo-only-provider-encryption-key-change-in-production",
    "changeme",
    "secret",
    "",
}


class Settings(BaseModel):
    """Typed environment-based settings."""

    app_name: str = "QuotaForge"
    app_version: str = "0.2.0"
    app_env: Literal["demo", "development", "production"] = Field(
        default_factory=lambda: os.getenv("APP_ENV", "demo").lower()  # type: ignore[arg-type]
    )
    operating_mode: Literal["demo", "live"] = Field(
        default_factory=lambda: os.getenv("OPERATING_MODE", "demo").lower()  # type: ignore[arg-type]
    )

    database_url: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./quotaforge_demo.db")
    )
    redis_url: str = Field(default_factory=lambda: os.getenv("REDIS_URL", ""))
    rate_limit_fail_mode: Literal["fallback_memory", "fail_closed"] = Field(
        default_factory=lambda: os.getenv("RATE_LIMIT_FAIL_MODE", "fallback_memory").lower()  # type: ignore[arg-type]
    )

    session_secret_key: str = Field(
        default_factory=lambda: os.getenv(
            "SESSION_SECRET_KEY",
            "demo-only-change-me-in-production-use-random-64-chars",
        ),
        repr=False,
    )
    api_key_pepper: str = Field(
        default_factory=lambda: os.getenv(
            "API_KEY_PEPPER",
            "demo-only-api-key-pepper-change-in-production",
        ),
        repr=False,
    )
    provider_encryption_key: str = Field(
        default_factory=lambda: os.getenv(
            "PROVIDER_ENCRYPTION_KEY",
            "demo-only-provider-encryption-key-change-in-production",
        ),
        repr=False,
    )
    session_ttl_hours: int = Field(
        default_factory=lambda: int(os.getenv("SESSION_TTL_HOURS", "24"))
    )
    cookie_secure: bool = Field(
        default_factory=lambda: os.getenv("COOKIE_SECURE", "false").lower() == "true"
    )
    cors_origins_raw: str = Field(
        default_factory=lambda: os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        )
    )
    app_base_url: str = Field(
        default_factory=lambda: os.getenv("APP_BASE_URL", "http://localhost:3000").rstrip("/")
    )

    # Self-service registration & email settings
    allow_self_registration: bool = Field(
        default_factory=lambda: os.getenv("ALLOW_SELF_REGISTRATION", "true").lower() == "true"
    )
    enable_dev_email_inbox: bool = Field(
        default_factory=lambda: os.getenv("ENABLE_DEV_EMAIL_INBOX", "false").lower() == "true"
    )
    dev_inbox_allow_unauth: bool = Field(
        default_factory=lambda: os.getenv("DEV_INBOX_ALLOW_UNAUTH", "false").lower() == "true"
    )
    allow_host_gemini_key_fallback: bool = Field(
        default_factory=lambda: os.getenv("ALLOW_HOST_GEMINI_KEY_FALLBACK", "false").lower() == "true"
    )
    smtp_host: str = Field(default_factory=lambda: os.getenv("SMTP_HOST", ""))
    smtp_port: int = Field(default_factory=lambda: int(os.getenv("SMTP_PORT", "587")))
    smtp_username: str = Field(default_factory=lambda: os.getenv("SMTP_USERNAME", ""))
    smtp_password: str = Field(default_factory=lambda: os.getenv("SMTP_PASSWORD", ""), repr=False)
    smtp_from_email: str = Field(
        default_factory=lambda: os.getenv("SMTP_FROM_EMAIL", "noreply@quotaforge.local")
    )
    smtp_use_tls: bool = Field(
        default_factory=lambda: os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    )

    # Live provider settings — read exclusively from environment variables or encrypted org credentials
    gemini_api_key: str = Field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY", ""), repr=False
    )
    gemini_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("GEMINI_TIMEOUT_SECONDS", "30"))
    )

    # Fixed upstream provider base URLs (never user-supplied)
    gemini_api_base_url: str = "https://generativelanguage.googleapis.com"

    # Gateway limits
    max_request_body_bytes: int = Field(
        default_factory=lambda: int(os.getenv("MAX_REQUEST_BODY_BYTES", str(512 * 1024)))
    )
    max_messages_per_request: int = 64
    max_prompt_chars: int = 120_000

    # Optional initial bootstrap admin
    bootstrap_admin_email: str = Field(
        default_factory=lambda: os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@quotaforge.local")
    )
    bootstrap_admin_password: str = Field(
        default_factory=lambda: os.getenv("BOOTSTRAP_ADMIN_PASSWORD", ""), repr=False
    )

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def is_demo_mode(self) -> bool:
        return self.operating_mode == "demo"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def dev_inbox_allowed(self) -> bool:
        # Local email previews are NEVER publicly accessible in production
        return not self.is_production and self.enable_dev_email_inbox

    def validate_startup(self) -> None:
        """Enforce security invariants before serving traffic."""
        if self.is_production:
            if self.session_secret_key in _WEAK_DEFAULT_SECRETS or len(self.session_secret_key) < 32:
                raise RuntimeError(
                    "Production startup blocked: SESSION_SECRET_KEY must be a strong random secret (>=32 chars)."
                )
            if self.api_key_pepper in _WEAK_DEFAULT_SECRETS or len(self.api_key_pepper) < 32:
                raise RuntimeError(
                    "Production startup blocked: API_KEY_PEPPER must be a strong random secret (>=32 chars)."
                )
            if (
                self.provider_encryption_key in _WEAK_DEFAULT_SECRETS
                or len(self.provider_encryption_key) < 32
            ):
                raise RuntimeError(
                    "Production startup blocked: PROVIDER_ENCRYPTION_KEY must be a strong random secret (>=32 chars)."
                )
            if self.is_demo_mode:
                raise RuntimeError(
                    "Production startup blocked: OPERATING_MODE=demo is not permitted in APP_ENV=production."
                )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
