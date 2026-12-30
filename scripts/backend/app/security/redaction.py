"""Secret redaction and CSV formula-injection protection."""

from __future__ import annotations

import re
from typing import Any

_SECRET_PATTERN = re.compile(
    r"(qf_(?:demo|live)_[A-Za-z0-9_\-]+|AIza[0-9A-Za-z_\-]{20,}|Bearer\s+[A-Za-z0-9._\-]+)",
    re.IGNORECASE,
)
_SENSITIVE_KEYS = {"password", "secret", "token", "api_key", "authorization", "cookie", "key_hash"}


def redact_text(value: str) -> str:
    """Replace any recognizable secret tokens in text."""
    return _SECRET_PATTERN.sub("[REDACTED]", value)


def redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys and token patterns in audit metadata."""
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if any(s in k.lower() for s in _SENSITIVE_KEYS):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = redact_dict(v)
        elif isinstance(v, str):
            cleaned[k] = redact_text(v)
        else:
            cleaned[k] = v
    return cleaned


def sanitize_csv_cell(value: Any) -> str:
    """Prevent spreadsheet formula injection (=, +, -, @, tab, CR) on CSV export."""
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{s}"
    return s
