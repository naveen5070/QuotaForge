# Changelog

## [0.2.0] - 2026-12-30

### Added
- Self-service organization registration (`/register`) with server-side owner assignment, password strength validation, and zero free provider credits.
- Strict multi-organization isolation across programs, participants, invitations, API keys, budgets, request logs, analytics, audit logs, and encrypted provider credentials.
- Guided 6-step organization onboarding wizard (`/admin/onboarding`) with per-organization Fernet-encrypted Gemini API key storage.
- Single-use, time-limited participant invitation workflow (`/admin/invitations`, `/accept-invitation`).
- Email verification, password recovery (`/forgot-password`, `/reset-password`), account/session management (`/admin/account`, `/participant/account`), and local development email inbox (`/dev-inbox`).
- Alembic migration `0002_multi_tenant_onboarding` preserving existing records, plus expanded backend tests and Playwright fresh-user E2E verification (`verify_fresh_user.spec.mjs`).

## [0.1.0] - 2026-12-30

### Added
- Initial open-source release of QuotaForge.
- OpenAI-compatible gateway endpoints (`/v1/chat/completions`, `/v1/models`, `/v1/balance`, `/v1/usage`).
- Atomic pre-flight budget reservation and idempotent settlement engine using integer micro-dollars.
- `DemoProvider` for deterministic local evaluation and `GeminiProvider` for live Google Gemini API integration.
- Admin Console with 15 KPIs, 8 Recharts visualizations, Programs, Participants, CSV bulk onboarding, API Keys, Request Logs, Unresolved Accounting reconciliation, Budget Simulator, Versioned Pricing, Audit Logs, and Settings.
- Participant Workspace with Overview, API Keys (generate/rotate/revoke), Usage History, Interactive Playground, and Integration Docs.
- Docker Compose configuration, Alembic migrations, GitHub Actions CI, and comprehensive documentation.
