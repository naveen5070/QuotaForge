# Security & Trust Boundaries

> **Note:** QuotaForge has not undergone an external third-party security audit.

## Implemented Controls
1. **Password Storage:** `hashlib.scrypt` with per-user 16-byte random salts and constant-time `hmac.compare_digest` verification.
2. **Session Management & CSRF:** Random 288-bit session tokens stored as keyed HMAC-SHA256 hashes (`UserSession`), delivered via `HttpOnly`, `SameSite=Lax` cookies. State-changing requests require a matching `X-CSRF-Token` header.
3. **API Key Protection:** Participant keys (`qf_demo_...` / `qf_live_...`) use 256-bit cryptographic randomness, are displayed **once** at creation, and are stored only as keyed HMAC-SHA256 verifiers.
4. **Upstream Secret Isolation:** `GEMINI_API_KEY` is read exclusively from backend environment variables, never persisted in the database, never returned by any API endpoint, and never bundled into the frontend.
5. **SSRF Prevention:** Upstream provider URLs are fixed constants (`https://generativelanguage.googleapis.com`); users cannot supply arbitrary provider endpoints.
6. **CSV Formula Injection Protection:** Exported CSV cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are prefixed with `'`.
7. **Production Startup Guardrails:** `APP_ENV=production` refuses startup if default `SESSION_SECRET_KEY` or `API_KEY_PEPPER` values are present or if `OPERATING_MODE=demo` is enabled.

## Trust Boundaries & Assumptions
- Administrators are trusted to manage programs, participants, and unresolved accounting entries.
- When running behind a reverse proxy in production, terminate TLS at the proxy and set `COOKIE_SECURE=true`.
- Prompt and response payloads are not stored in `GatewayRequest` by default.
