# Testing Guide

## Backend Tests
All unit/gateway tests run offline without external API keys (SQLite WAL):
```bash
cd backend
python -m pytest -v
```
To also execute the dedicated **PostgreSQL integration tests** (`tests/test_postgres_integration.py`):
```bash
export TEST_DATABASE_URL="postgresql+psycopg://quotaforge:quotaforge@localhost:5432/quotaforge_test"
cd backend && python -m pytest -v
```
Coverage includes:
- Authentication, session expiration, CSRF validation, and participant isolation.
- Key generation, rotation (preserving consumed credits), revocation, and expiration.
- Program pause/resume, schedule expiration, model allowlists, and rate limiting.
- Atomic concurrent budget reservations, simultaneous settlements, duplicate settlement attempts, release-vs-settle races, UTC daily budget enforcement, and over-reservation discrepancy logging.
- Mocked `GeminiProvider` tests (valid `usageMetadata`, missing `usageMetadata`, and timeout -> `unresolved`).
- CSV validation preview, formula-injection-safe export, and the 9-step demo journey.

## Linting & Frontend Tests
```bash
cd backend && ruff check app tests
cd frontend && npm test && npm run build
```

## CI Pipeline
`.github/workflows/ci.yml` runs `ruff` linting, Alembic migrations against PostgreSQL 16, `pytest` with Redis 7, and frontend `npm test` + `npm run build`.
