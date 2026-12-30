# QuotaForge API Reference

Interactive OpenAPI documentation is available at `http://localhost:8000/docs` when the backend is running.

## Health & Readiness
- `GET /health`: Returns service status and active `operating_mode` (`demo` or `live`).
- `GET /ready`: Verifies database connectivity and reports whether `GEMINI_API_KEY` is configured.

## OpenAI-Compatible Gateway (`/v1/*`)
Authenticate with `Authorization: Bearer <PARTICIPANT_API_KEY>`.

- `POST /v1/chat/completions`
  - Supported fields: `model`, `messages` (`system`, `user`, `assistant`), `max_tokens`, `temperature`, `stream` (must be `false`).
  - Optional header: `Idempotency-Key` to prevent duplicate charges on client retries.
  - Returns normalized `chat.completion` JSON plus `quotaforge` accounting metadata (`request_id`, `is_simulated`, `accounting_state`, `estimated_cost_usd`, `remaining_balance_usd`, `latency_ms`).
- `GET /v1/models`: Lists models enabled for the caller's program, key, and current operating mode.
- `GET /v1/balance`: Returns allocated, consumed, reserved, and available participant credits.
- `GET /v1/usage`: Returns aggregate request and token counts for the key's participant.

## Authentication (`/api/auth/*`)
- `POST /api/auth/login`: Email + password login; sets `qf_session` HttpOnly cookie and returns `csrf_token`.
- `POST /api/auth/demo-login`: Available only in `demo` mode to switch between `admin` and `participant` demo roles.
- `POST /api/auth/logout`: Requires `X-CSRF-Token`; revokes active session.
- `GET /api/auth/me`: Returns current user, role, `csrf_token`, and operating mode.

## Participant & Admin Endpoints
- Participant (`/api/participant/*`): `/overview`, `/api-keys`, `/api-keys/{id}/rotate`, `/api-keys/{id}/revoke`, `/requests`, `/playground`.
- Admin (`/api/admin/*`): `/analytics/overview`, `/programs/*`, `/participants/*`, `/api-keys/*`, `/models/*`, `/requests/*`, `/accounting/unresolved/*`, `/budget-simulator`, `/audit-logs`, `/settings/*`, `/demo/reset`.
