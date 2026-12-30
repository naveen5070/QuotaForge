# Testing Guide

## Backend Tests
All backend tests run completely offline without external API keys:
```bash
cd backend
python -m pytest -v
```
Coverage includes:
- Authentication, session expiration, CSRF validation, and participant isolation.
- Key generation, rotation (preserving consumed credits), revocation, and expiration.
- Program pause/resume, schedule expiration, model allowlists, and rate limiting.
- Atomic concurrent budget reservations (`ThreadPoolExecutor` simulation), idempotency keys, and unresolved accounting reconciliation.
- Mocked `GeminiProvider` tests (valid `usageMetadata`, missing `usageMetadata`, and timeout -> `unresolved`).
- CSV validation preview, formula-injection-safe export, and the 9-step demo journey.

## Frontend Tests & Build
```bash
cd frontend
npm test
npm run build
```

## CI Pipeline
`.github/workflows/ci.yml` runs `ruff` linting, Alembic migrations against PostgreSQL 16, `pytest` with Redis 7, and frontend `npm test` + `npm run build`.
