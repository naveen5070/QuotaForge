# Organization & Participant Onboarding Guide

QuotaForge separates **Demo Mode** (zero-setup local evaluation with synthetic data) from **Self-Service Organization Onboarding** (isolated multi-tenant workspaces).

## 1. Registering a New Organization

1. Navigate to `/register` (or click **Get Started Free** on `/`).
2. Enter your full name, email address, organization name, and a password (10+ characters with uppercase, lowercase, and a number or symbol).
3. Submitting the form atomically creates:
   - An isolated `Organization` with **zero real provider credits** (`0.00` allocated).
   - Your user account with `role="admin"` and `OrganizationMembership` `role="owner"`.
   - An HttpOnly session cookie + CSRF token.
4. A single-use email verification token is sent via SMTP (or captured in `/dev-inbox` when `ENABLE_DEV_EMAIL_INBOX=true` and `APP_ENV!=production`).

To disable public self-registration in private deployments, set:
```env
ALLOW_SELF_REGISTRATION=false
```

## 2. Guided Onboarding Wizard (`/admin/onboarding`)

1. **Organization Profile:** Confirm organization name, intended use (hackathon, university/bootcamp, internal team, evaluation), expected participants, and timezone.
2. **Operating Mode:** Choose between:
   - **Simulated Provider:** Uses `DemoProvider` with deterministic responses while exercising real auth, rate limits, reservations, and micro-dollar ledger accounting.
   - **Real AI Provider (Gemini):** Requires your own Google Gemini API key. QuotaForge never supplies free live provider credits.
3. **Provider Configuration:** In live mode, enter your Gemini API key. It is encrypted server-side using Fernet (`PROVIDER_ENCRYPTION_KEY`) and stored in `provider_credentials`. Only a masked prefix/suffix is ever returned to the frontend.
4. **Create First Program:** Define program budget, daily spend cap, default participant credits, allowed models, and schedule.
5. **Invite Participants:** Send single-use, time-limited invitations or bulk-import via CSV.
6. **Verify First Request:** Participants join, generate a `qf_live_...` key, and execute requests through `/v1/chat/completions` or the Playground.

## 3. Participant Invitation Flow

1. Admin creates an invitation on `/admin/invitations` (selecting email, program, credit allocation, and expiry days).
2. The raw invitation token is hashed (`SHA-256` + `API_KEY_PEPPER`) before storage; only the hash is persisted.
3. Participant opens `/accept-invitation?token=...`, reviews organization, program, and allocated budget, sets a password (or confirms their existing password), and joins.
4. Accepted invitations cannot be reused. Pending invitations can be resent (issuing a fresh token) or revoked.

## 4. Email Verification & Password Recovery

- `/verify-email?token=...` validates single-use verification tokens.
- `/forgot-password` returns a generic response regardless of whether the email exists (preventing account enumeration).
- `/reset-password?token=...` updates the password hash, marks the token used, and revokes all existing sessions for that user.
- In local development (`ENABLE_DEV_EMAIL_INBOX=true`, `APP_ENV!=production`), `/dev-inbox` displays captured verification, reset, and invitation emails without requiring paid SMTP services.
