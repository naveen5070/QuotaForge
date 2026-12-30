# Fresh-User End-to-End Verification Report

**Date:** 2026-12-30  
**Scope:** End-to-end verification of first-time organization registration, email verification, guided onboarding, participant invitations, gateway accounting, password recovery, cross-organization isolation, and persistence across backend restarts.

## Automated & Browser Test Summary

| Check | Command / Target | Result | Notes |
| --- | --- | --- | --- |
| Backend Lint | `python -m ruff check app tests` | **PASS** | 0 errors |
| Backend Unit & Integration Suite | `python -m pytest -v` | **PASS** | 25 passed, 1 skipped (`test_postgres_integration.py` requires `TEST_DATABASE_URL`, executed in CI) |
| Alembic Migrations (Empty + 0001→0002) | `test_alembic_migrations_empty_and_upgrade_from_0001` | **PASS** | Verified both empty DB `upgrade head` and legacy `0001` data-preserving upgrade |
| Frontend Unit & Component Suite | `npm test` (Vitest) | **PASS** | 4 passed (`tests/App.test.jsx`) |
| Frontend Production Build | `npm run build` (Vite) | **PASS** | Production `dist/` bundle generated cleanly |
| Playwright E2E (Demo + Fresh User) | `npx playwright test --reporter=list` | **PASS** | 2 passed (`verify_app.spec.mjs` + `verify_fresh_user.spec.mjs`), 0 unexpected console errors, 0 5xx responses |
| Backend Restart Persistence | Restart `uvicorn` against `e2e_fresh.db` | **PASS** | Verified registered org, accepted invitation, request logs, and deducted balance persisted |
| Responsive Viewports (1440, 768, 390) | Playwright viewport assertions | **PASS** | Zero horizontal overflow (`scrollWidth <= innerWidth + 2`) |
| Live Gemini API Call | External Gemini endpoint | **NOT VERIFIED** | No paid external `GEMINI_API_KEY` configured during local verification |

## Fresh-User Journeys Verified in Real Chromium Browser

1. **Journey A — New Organization:** Opened `/`, clicked **Get Started Free**, registered a new organization on `/register`, retrieved the verification link from `/dev-inbox`, verified email on `/verify-email`, completed the 6-step wizard on `/admin/onboarding`, created a program, and issued a participant invitation.
2. **Journey B — New Participant:** In a fresh isolated browser context, opened the invitation from `/dev-inbox`, reviewed organization/program details on `/accept-invitation`, created a participant password, verified `$2.5000` balance, generated a `qf_...` API key, and executed a Playground request.
3. **Journey C — Gateway Accounting & Revocation:** Sent an independent HTTP `POST /v1/chat/completions` request using the generated participant key, verified the exact `request_id` in `/admin/requests`, revoked the key, and confirmed subsequent gateway calls returned `401`.
4. **Journey D — Password Recovery:** Signed out, requested a password reset on `/forgot-password`, opened the reset link from `/dev-inbox`, set a new password on `/reset-password`, verified the old password failed, signed in with the new password, and confirmed the reset token could not be reused.
5. **Journey E — Organization Isolation:** Registered a second independent organization in a separate browser context and verified zero cross-tenant visibility across programs and request logs.
6. **Journey F — Persistence:** Stopped and restarted the `uvicorn` backend against the same SQLite database and verified login, accepted invitation status, request logs, and deducted balance persisted.
7. **Journey G — Demo Mode:** Verified one-click **Explore Admin Demo** and **Explore Participant Demo** workflows in `verify_app.spec.mjs`.
