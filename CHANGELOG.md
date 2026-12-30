# Changelog

## [0.1.0] - 2026-12-30

### Added
- Initial open-source release of QuotaForge.
- OpenAI-compatible gateway endpoints (`/v1/chat/completions`, `/v1/models`, `/v1/balance`, `/v1/usage`).
- Atomic pre-flight budget reservation and idempotent settlement engine using integer micro-dollars.
- `DemoProvider` for deterministic local evaluation and `GeminiProvider` for live Google Gemini API integration.
- Admin Console with 15 KPIs, 8 Recharts visualizations, Programs, Participants, CSV bulk onboarding, API Keys, Request Logs, Unresolved Accounting reconciliation, Budget Simulator, Versioned Pricing, Audit Logs, and Settings.
- Participant Workspace with Overview, API Keys (generate/rotate/revoke), Usage History, Interactive Playground, and Integration Docs.
- Docker Compose configuration, Alembic migrations, GitHub Actions CI, and comprehensive documentation.
