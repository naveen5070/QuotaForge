# Known Limitations

1. **Estimated Cost Enforcement:** Pre-flight reservations use a conservative token estimate based on character length and `max_tokens`. Actual upstream provider billing depends on provider tokenization and upstream pricing changes. QuotaForge does not guarantee 100% parity with upstream cloud invoices.
2. **Non-Streaming Gateway Only:** `POST /v1/chat/completions` currently supports `stream=false` only. Streaming (`stream=true`) is intentionally disabled until chunked SSE accounting and mid-stream cancellation reconciliation are implemented.
3. **Single-Process Concurrency Limiter:** While RPM/TPM rate limits use atomic Redis Lua scripts when `REDIS_URL` is configured, the in-flight concurrency counter currently uses process-local memory.
4. **Live Gemini Verification:** The `GeminiProvider` adapter is verified against official REST schema documentation and mocked `httpx` tests; live end-to-end calls require a user-supplied `GEMINI_API_KEY` in `OPERATING_MODE=live`.
5. **No External Security Audit:** QuotaForge implements standard security controls (`scrypt`, `HttpOnly` cookies, CSRF tokens, HMAC-SHA256 API keys), but has not undergone a third-party penetration test.
