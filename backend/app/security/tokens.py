"""Cryptographic API key and session token utilities."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(frozen=True)
class GeneratedApiKey:
    plaintext: str
    prefix: str
    masked: str
    key_hash: str


def hash_api_key(plaintext_key: str) -> str:
    """Compute a keyed HMAC-SHA256 verifier for an API key."""
    pepper = get_settings().api_key_pepper.encode("utf-8")
    return hmac.new(pepper, plaintext_key.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_api_key(operating_mode: str) -> GeneratedApiKey:
    """Generate a cryptographically random participant API key."""
    prefix = "qf_demo_" if operating_mode == "demo" else "qf_live_"
    secret_part = secrets.token_urlsafe(32)
    plaintext = f"{prefix}{secret_part}"
    tail = secret_part[-4:]
    masked = f"{prefix}****{tail}"
    return GeneratedApiKey(
        plaintext=plaintext,
        prefix=prefix,
        masked=masked,
        key_hash=hash_api_key(plaintext),
    )


def hash_session_token(raw_token: str) -> str:
    """Compute a keyed HMAC-SHA256 hash of a session cookie token."""
    secret = get_settings().session_secret_key.encode("utf-8")
    return hmac.new(secret, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_session_tokens() -> tuple[str, str, str]:
    """Return (raw_session_token, session_token_hash, csrf_token)."""
    raw = secrets.token_urlsafe(36)
    csrf = secrets.token_urlsafe(24)
    return raw, hash_session_token(raw), csrf
