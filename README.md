# QuotaForge

**Distribute AI access. Control spending. Understand usage.**

QuotaForge is an open-source LLM API gateway and credit management platform built for hackathon organizers, educational institutions, AI training companies, developer communities, and internal AI teams.

> *Inspired by a real-world requirement for distributing and monitoring AI API credits across hackathon participants.*

---

## The Problem

Organizers running hackathons, bootcamps, or workshops want to give participants hands-on access to LLM APIs (such as Google Gemini) without:
- Sharing master provider API keys.
- Risking runaway bills from infinite loops or leaked keys.
- Losing visibility into per-participant, per-program, and per-model consumption.

QuotaForge solves this by issuing scoped participant API keys, enforcing shared rate limits, reserving budgets atomically before each model call, and reconciling actual token costs in integer micro-dollars.

---

## 2-Minute Evaluation Guide (Zero External API Keys Required)

QuotaForge defaults to **Demo Mode**, which uses a deterministic simulated LLM provider (`DemoProvider`) and synthetic 30-day historical data while exercising the **exact** authentication, rate-limiting, atomic budget reservation, and ledger settlement pipeline.

1. **Start the backend & frontend** (or `docker compose up --build` if Docker is installed):
   - Backend: `cd backend && uvicorn app.main:app --port 8000`
   - Frontend: `cd frontend && npm run dev`
2. Open **http://localhost:3000** in your browser.
3. Click **Explore Participant Demo** on the landing page:
   - View your remaining balance, assigned program, and allowed models.
   - Go to **API Keys** → **Generate API Key** (copied automatically to Playground).
   - Go to **Playground** → **Execute Request** → observe tokens, simulated cost, and remaining balance decrease.
4. Click **Switch to Admin Demo** in the sidebar:
   - Observe the same request in **Request Logs** and **Overview** analytics.
   - Revoke the key in **API Keys**, switch back to Participant, and confirm subsequent requests are rejected (`401`).

---

## Application Screenshots (Captured in Demo Mode)

| Landing Page | Organization Registration |
| --- | --- |
| ![Landing Page](docs/screenshots/landing.png) | ![Organization Registration](docs/screenshots/register.png) |

| Guided Onboarding | Participant Invitations |
| --- | --- |
| ![Guided Onboarding](docs/screenshots/onboarding.png) | ![Participant Invitations](docs/screenshots/invitations.png) |

| Admin Overview | Participant Dashboard |
| --- | --- |
| ![Admin Dashboard](docs/screenshots/admin-dashboard.png) | ![Participant Dashboard](docs/screenshots/participant-dashboard.png) |

| Interactive API Playground | Program Management |
| --- | --- |
| ![API Playground](docs/screenshots/api-playground.png) | ![Program Management](docs/screenshots/program-management.png) |

| API Key Management | Request Logs |
| --- | --- |
| ![API Key Management](docs/screenshots/api-key-management.png) | ![Request Logs](docs/screenshots/request-logs.png) |

| Budget Simulator | Local Dev Email Inbox | Mobile Interface |
| --- | --- | --- |
| ![Budget Simulator](docs/screenshots/budget-simulator.png) | ![Local Dev Email Inbox](docs/screenshots/dev-inbox.png) | ![Mobile Interface](docs/screenshots/mobile-interface.png) |

---

## Self-Service Organization Onboarding & Invitations

New organizations can register directly without seeding demo data or sharing credentials:
1. Click **Get Started Free** (`/register`) to create an isolated organization and owner account (starts with `$0.00` real provider credits).
2. Verify email via SMTP or the built-in local test inbox (`/dev-inbox`, enabled only when `APP_ENV!=production`).
3. Complete the **Guided Onboarding Wizard** (`/admin/onboarding`) to choose **Simulated Provider** or connect your own **Gemini API key** (encrypted server-side via `PROVIDER_ENCRYPTION_KEY`), create a program, and invite participants.
4. Participants accept their single-use invitation link (`/accept-invitation`), set a password, and generate scoped `qf_live_...` keys.
5. See [docs/ONBOARDING.md](docs/ONBOARDING.md), [docs/ORGANIZATION_ISOLATION.md](docs/ORGANIZATION_ISOLATION.md), and [docs/FRESH_USER_TEST_REPORT.md](docs/FRESH_USER_TEST_REPORT.md) for details.

---

## Architecture

```mermaid
flowchart LR
    P[Participant App / Playground] -->|Bearer qf_...| GW[FastAPI Gateway /v1/chat/completions]
    A[Admin & Participant UI - React] -->|HttpOnly Cookie + CSRF| API[Management & Analytics API]
    GW --> AUTH[HMAC Key & Schedule Check]
    AUTH --> RL[Rate Limiter: Redis Lua / In-Memory]
    RL --> LEDGER[Atomic Budget Reservation - SQLite / PostgreSQL]
    LEDGER -->|Tx Closed Before Network Call| PROV{Operating Mode}
    PROV -->|DEMO| DEMO[DemoProvider - Simulated]
    PROV -->|LIVE| GEM[GeminiProvider - generativelanguage.googleapis.com]
    DEMO --> SETTLE[Idempotent Settlement & Ledger Entry]
    GEM --> SETTLE
    SETTLE --> DB[(PostgreSQL / SQLite)]
```

### Request Lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant G as QuotaForge Gateway
    participant R as Rate Limiter
    participant D as Database Ledger
    participant L as LLM Provider

    C->>G: POST /v1/chat/completions (Bearer qf_...)
    G->>D: Verify HMAC key, participant, program schedule, model allowlist
    G->>R: Check Program RPM/TPM, Key RPM, Concurrency
    G->>D: Atomic UPDATE reserve_budget (Org -> Program -> Participant)
    Note over D: Transaction committed & closed before network I/O
    G->>L: Forward normalized request (explicit timeout, no blind retries)
    alt Usage metadata returned
        L-->>G: Response + usageMetadata
        G->>D: Settle actual cost & release unused reservation
    else Uncertain outcome (timeout / missing usage)
        L-->>G: Timeout / Incomplete metadata
        G->>D: Mark reservation unresolved for admin reconciliation
    else Definitive non-billable error (401/429)
        L-->>G: Error
        G->>D: Release 100% of reservation
    end
    G-->>C: Normalized JSON + accounting metadata
```

---

## Features & Implementation Status

| Feature | Status | Notes |
| --- | --- | --- |
| OpenAI-compatible `POST /v1/chat/completions`, `GET /v1/models`, `/v1/balance`, `/v1/usage` | Implemented | Non-streaming supported; streaming intentionally disabled |
| Demo Mode (`DemoProvider`) & Live Mode (`GeminiProvider`) | Implemented | Strict separation; never falls back from live to simulated |
| Integer micro-dollar (`1 USD = 1,000,000 µ$`) accounting ledger | Implemented | Atomic conditional SQL updates + idempotency keys |
| Unresolved accounting queue & admin reconciliation | Implemented | Handles timeouts and missing provider usage metadata |
| HttpOnly session cookies + CSRF + HMAC-SHA256 API keys | Implemented | Plaintext key shown once; scrypt password hashing |
| Admin Dashboard (15 KPIs, 8 Recharts charts, filters, warnings) | Implemented | Backed by real database queries |
| Programs (create, pause/resume, bulk credits, CSV completion report) | Implemented | Schedule expiry enforced at request time |
| Participants (CRUD, search/filter, CSV validation preview & import) | Implemented | Formula-injection safe CSV exports |
| Hackathon Budget Simulator & Versioned Model Pricing | Implemented | Historical costs remain immutable on price updates |
| Participant Dashboard, Key Rotation, & Interactive Playground | Implemented | Playground routes through the real gateway pipeline |

---

## Technology Stack

- **Frontend:** React 18, Vite, Tailwind CSS, React Router, TanStack Query, Recharts, Lucide React
- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2, Pydantic, Alembic, HTTPX, Pytest
- **Data & Rate Limiting:** PostgreSQL 16 + Redis 7 (Docker/Production) or SQLite WAL + In-Memory fallback (zero-dependency local evaluation)

---

## Setup & Running Locally

### Option 1: Docker Compose (Recommended for Full Stack)

```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- OpenAPI Docs: `http://localhost:8000/docs`

### Option 2: Windows PowerShell (No Docker Required)

```powershell
.\scripts\setup.ps1
```
Then in two terminals:
```powershell
cd backend; uvicorn app.main:app --reload --port 8000
```
```powershell
cd frontend; npm run dev
```

### Option 3: Linux / macOS (No Docker Required)

```bash
bash scripts/setup.sh
```

---

## Live Gemini Configuration

> **Verification Note:** Live upstream calls to the Google Gemini API have **not** been executed against a paid key; `GeminiProvider` is currently verified against the official `v1beta/models/{model}:generateContent` REST specification and mocked `httpx` unit tests.

1. Set `OPERATING_MODE=live` and `APP_ENV=development` (or `production` with strong `SESSION_SECRET_KEY` and `API_KEY_PEPPER`).
2. Set `GEMINI_API_KEY=<your-google-ai-studio-key>` in `.env` (read exclusively by the backend).
3. In Admin → **Models and Pricing**, configure verified per-million-token pricing for `gemini-2.5-flash` / `gemini-2.5-pro` and check **Mark pricing as verified**.

---

## Testing

```bash
# Backend tests (offline, deterministic, no paid API keys required)
cd backend && python -m pytest -v

# Frontend tests & build
cd frontend && npm test && npm run build
```

---

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Accounting & Budget Engine](docs/ACCOUNTING.md)
- [Security & Trust Boundaries](docs/SECURITY.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Testing Guide](docs/TESTING.md)
- [Demo Evaluation Guide](docs/DEMO_GUIDE.md)
- [Known Limitations](docs/LIMITATIONS.md)

## License

MIT License — see [LICENSE](LICENSE).

## Author

Jillella Naveen Kumar Reddy  
GitHub: https://github.com/naveen5070

## Development

Built using AI-assisted development tools for implementation, testing and debugging.
