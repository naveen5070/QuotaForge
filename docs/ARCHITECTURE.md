# QuotaForge Architecture

QuotaForge is a modular monolith built with FastAPI, SQLAlchemy 2, React, and Vite.

## Internal Backend Modules (`backend/app/`)

- `core/`: Environment-based configuration (`Settings`), startup security checks, and UTC time normalization.
- `models/`: Normalized SQLAlchemy 2.0 ORM entities (`Organization`, `User`, `UserSession`, `Program`, `ParticipantProfile`, `ApiKey`, `ModelCatalog`, `ModelPricingVersion`, `BudgetAccount`, `BudgetReservation`, `AccountingLedgerEntry`, `GatewayRequest`, `AuditEvent`).
- `security/`: `scrypt` password hashing, HMAC-SHA256 API key & session token verifiers, CSRF validation, RBAC dependencies, and secret/CSV formula redaction.
- `providers/`: Provider-agnostic interface (`BaseProvider`), `DemoProvider` (deterministic local simulation), and `GeminiProvider` (official Gemini REST API via `httpx`).
- `accounting/`: Integer micro-dollar (`1 USD = 1,000,000 µ$`) `Decimal` pricing calculator and atomic conditional-SQL reservation/settlement ledger.
- `gateway/`: 20-step request lifecycle orchestrator and shared rate limiter (Redis Lua script with configurable in-memory fallback).
- `api/`: REST routers for `/v1/*` gateway endpoints, `/api/auth/*`, `/api/participant/*`, and `/api/admin/*`.

## Database Entity-Relationship Diagram

```mermaid
erDiagram
    ORGANIZATION ||--o{ PROGRAM : owns
    USER ||--o| PARTICIPANT_PROFILE : has
    USER ||--o{ USER_SESSION : opens
    PROGRAM ||--o{ PARTICIPANT_PROFILE : enrolls
    PARTICIPANT_PROFILE ||--o{ API_KEY : owns
    MODEL_CATALOG ||--o{ MODEL_PRICING_VERSION : versions
    BUDGET_ACCOUNT ||--o{ ACCOUNTING_LEDGER_ENTRY : records
    BUDGET_RESERVATION ||--o{ ACCOUNTING_LEDGER_ENTRY : settles
    PARTICIPANT_PROFILE ||--o{ GATEWAY_REQUEST : submits
    API_KEY ||--o{ GATEWAY_REQUEST : authenticates
```
