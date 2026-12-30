# Multi-Organization Isolation

QuotaForge enforces strict server-side tenant isolation across all organizations.

## Data Ownership Model

- **`Organization`**: Top-level tenant boundary (`id`, `slug`, `is_demo`, `operating_mode`).
- **`OrganizationMembership`**: Maps `user_id` to `organization_id` with `role` (`owner`, `admin`, `participant`).
- **`Program`**, **`ParticipantProfile`**, **`Invitation`**, **`ProviderCredential`**, **`AuditEvent`**: All carry `organization_id` foreign keys and indexes.
- **`ApiKey`**, **`GatewayRequest`**, **`UsageRecord`**, **`BudgetReservation`**: Scoped via `program_id` / `participant_id` belonging to a single organization.

## Server-Side Enforcement

1. `AuthContext` (`backend/app/security/deps.py`) resolves the authenticated user's `OrganizationMembership` and `organization_id` directly from the database session—never from client-supplied headers or query parameters.
2. Every admin endpoint (`admin_analytics.py`, `admin_programs.py`, `admin_participants.py`, `admin_ops.py`, `onboarding.py`, `invitations.py`) filters queries by `auth.organization_id` and verifies ownership (`_get_org_program`, `_get_org_participant`) before reads, mutations, or CSV exports.
3. **Demo Isolation:**
   - `Organization.is_demo=True` marks the synthetic demo organization.
   - `POST /api/auth/demo-login` only issues sessions for `is_demo=True` organizations and is disabled outside `OPERATING_MODE=demo`.
   - `POST /api/admin/ops/demo/reset` only operates on `auth.organization.is_demo == True`.
   - Demo organizations are strictly blocked from calling live external providers.
4. **Provider Credential Isolation:**
   - Each organization's Gemini API key is encrypted with `PROVIDER_ENCRYPTION_KEY` (Fernet authenticated encryption) in `provider_credentials`.
   - An organization never has access to another organization's provider credentials or the host's default `GEMINI_API_KEY` unless explicitly configured for that deployment.
