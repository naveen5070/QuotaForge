"""Authenticated encryption for organization-specific provider credentials."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet

from app.core.config import get_settings


def _fernet() -> Fernet:
    raw_secret = get_settings().provider_encryption_key.encode("utf-8")
    derived = hashlib.sha256(raw_secret).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_provider_secret(plaintext: str) -> str:
    """Encrypt an organization provider API key with authenticated encryption (Fernet AES-CBC+HMAC)."""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_provider_secret(ciphertext: str) -> str:
    """Decrypt an organization provider API key."""
    return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")


def mask_provider_secret(plaintext: str) -> str:
    """Return a non-sensitive masked preview of a provider key."""
    cleaned = plaintext.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}****{cleaned[-4:]}"
