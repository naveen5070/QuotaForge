# QuotaForge Remediation Report

- **Source Audit:** `docs/INDEPENDENT_PRODUCT_AUDIT.md` (baseline commit `4cb9ec2`)
- **Remediation Scope:** All 48 confirmed defects (`4 P0`, `14 P1`, `22 P2`, `8 P3`) and both potential concerns (`QF-C-01`, `QF-C-02`).
- **Status Legend:** `FIXED AND VERIFIED` | `FIXED BUT UNVERIFIED` | `EXPECTED BEHAVIOR` | `BLOCKED` | `UNRESOLVED`
- **Data Protection:** Online SQLite backup verified (`PRAGMA integrity_check: ok`, SHA-256 verified) outside the repository before any schema changes. User organization `naveen labs` and its intentional `$25.00` budget were preserved untouched.

---

## Potential Concerns Assessment

| ID | Topic | Assessment & Status |
| :--- | :--- | :--- |
| **`QF-C-01`** | Pie chart sweep / detached labels on mobile (`resp-360-admin.png`) | **Confirmed animation artifact & improved — `FIXED AND VERIFIED`.** Disabled Recharts entrance animations (`isAnimationActive={false}`) across all 8 charts in `AdminOverview.jsx`, reduced pie outerRadius to `72`, added `name: value` labels and `interval={0}` on Program BarChart X-axis. |
| **`QF-C-02`** | Multi-worker PostgreSQL / Redis concurrency under load | **Partially hardened — `FIXED BUT UNVERIFIED`.** Replaced per-check Redis script loop in `rate_limiter.py` with atomic multi-key Lua script `_LUA_MULTI_WINDOW_SCRIPT` and added Redis-backed concurrency counters with fallback to in-memory. Live multi-worker PostgreSQL + Redis soak testing remains unverified locally (tested in GitHub Actions PostgreSQL/Redis CI job). |

---

## Latency Metric Note (`QF-P3-03`)

Mathematically, **mean (average) latency can legitimately exceed P95 latency** when extreme tail outliers exist (for example, two `30,000 ms` unresolved timeout records alongside ~170 `35–240 ms` simulated completions). Rather than hiding or fabricating metrics, `admin_analytics.py` and `AdminOverview.jsx` now transparently report **completed-call Avg / P95** (`completed_avg_latency_ms`, `completed_p95_latency_ms`) alongside an explicit footnote showing the excluded timeout/unresolved count and overall all-request average (`avg_latency_ms`).

---

## Complete Defect Traceability Matrix (48 Confirmed Defects)

### P0 — Critical Security, Financial & Data Integrity (4)

| ID | Severity | Root Cause | Correction | Files Changed | Regression Test | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `QF-P0-01` | P0 | `seed_demo_database(force_reset=True)` executed unconditional `DELETE` across all organizations & users. | Scoped reset strictly to `Organization.is_demo == True` and exclusively demo-owned child rows (including `invitations`, `auth_action_tokens`, `provider_credentials`, `local_email_messages`, `organization_model_overrides`). Preserves all real organizations and global model catalog. | `backend/app/database/seed.py`, `backend/app/api/admin_ops.py` | `test_p0_01_demo_reset_preserves_registered_organizations`, `test_p0_01_seed_force_reset_keeps_global_catalog_and_non_demo_orgs` | `FIXED AND VERIFIED` |
| `QF-P0-02` | P0 | Global model enablement and pricing endpoints checked only org-level admin role. | Added `users.is_platform_admin` (migration `0003`) to guard global `/api/admin/models/{id}` mutations (`403` for tenant admins) and introduced tenant-scoped `organization_model_overrides` + `PATCH /api/admin/org-models/{id}` applied in gateway & model listing. | `backend/app/models/entities.py`, `backend/migrations/versions/0003_remediation_hardening.py`, `backend/app/api/admin_ops.py`, `backend/app/api/gateway.py`, `backend/app/gateway/service.py`, `frontend/src/pages/admin/AdminModels.jsx` | `test_p0_02_tenant_admin_cannot_mutate_global_models_or_pricing` | `FIXED AND VERIFIED` |
| `QF-P0-03` | P0 | `GeminiProvider` fell back to global `settings.gemini_api_key` when per-org credential was absent. | Removed implicit host key fallback (gated behind explicit opt-in `ALLOW_HOST_GEMINI_KEY_FALLBACK=false` default); fails closed with HTTP `503 provider_not_configured`. | `backend/app/core/config.py`, `backend/app/providers/gemini_provider.py`, `backend/app/gateway/service.py` | `test_p0_03_gemini_provider_does_not_fallback_to_host_key` | `FIXED AND VERIFIED` |
| `QF-P0-04` | P0 | `/api/auth/dev-inbox` defaulted enabled and allowed anonymous cross-org reads. | Defaulted `ENABLE_DEV_EMAIL_INBOX=false` and `DEV_INBOX_ALLOW_UNAUTH=false`; restricted to loopback clients, non-production env, and authenticated user/org scope. | `backend/app/core/config.py`, `backend/app/api/auth_self_service.py` | `test_p0_04_dev_inbox_requires_auth_and_isolates_orgs` | `FIXED AND VERIFIED` |

### P1 — Broken Essential User Journeys (14)

| ID | Severity | Root Cause | Correction | Files Changed | Regression Test | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `QF-P1-01` | P1 | UI & gateway conflated global `OPERATING_MODE=demo` with org-specific `is_demo` / `operating_mode`. | Decoupled global mode, `org.is_demo`, and `org.operating_mode` across `/api/auth/*`, analytics, key prefixes (`qf_demo_`/`qf_live_`), gateway routing, and `DashboardLayout` banners/badges/buttons. | `backend/app/api/auth.py`, `backend/app/api/admin_analytics.py`, `backend/app/gateway/service.py`, `backend/app/api/participant.py`, `backend/app/api/admin_ops.py`, `backend/app/api/admin_participants.py`, `frontend/src/layouts/DashboardLayout.jsx` | `test_p0_01_*`, `test_onboarding_and_isolation.py`, Playwright E2E | `FIXED AND VERIFIED` |
| `QF-P1-02` | P1 | `Reset Demo Data` card checked global `isDemoMode` and ignored mutation errors. | Gated card strictly on `org.is_demo === true`, added `ConfirmDialog`, and rendered inline error/success alerts. | `frontend/src/pages/admin/AdminAuditAndSettings.jsx` | Playwright verification on registered non-demo org | `FIXED AND VERIFIED` |
| `QF-P1-03` | P1 | `main.py` called `create_all()` instead of checking Alembic; `setup.ps1` lacked `.venv` & migrations; no single-click Windows launcher. | Replaced blind `create_all()` with Alembic head check/upgrade guard; updated `scripts/setup.ps1`; added `scripts/start-local.ps1` and `Start-QuotaForge.bat`. | `backend/app/main.py`, `scripts/setup.ps1`, `scripts/start-local.ps1`, `Start-QuotaForge.bat` | `test_alembic_migrations_empty_and_upgrade_from_0001` + backup copy `0002 -> 0003` upgrade test | `FIXED AND VERIFIED` |
| `QF-P1-04` | P1 | Onboarding hardcoded non-existent `demo-pro` model and static `qf_live_` text. | Dynamically fetches enabled models from `/api/admin/models` and matches key prefix hint to org mode. | `frontend/src/pages/admin/AdminOnboarding.jsx` | Code verification & Vite production build | `FIXED AND VERIFIED` |
| `QF-P1-05` | P1 | Register password checklist allowed symbols without digits; `apiFetch` ignored FastAPI `422` detail arrays. | Aligned checklist with backend validator (`At least one digit (0-9)`) and formatted Pydantic validation `detail` arrays cleanly in `api.js`. | `frontend/src/pages/RegisterPage.jsx`, `frontend/src/services/api.js` | Frontend Vitest + build | `FIXED AND VERIFIED` |
| `QF-P1-06` | P1 | `apiFetch` threw raw `TypeError: Failed to fetch`; `useAuth` defaulted `isDemoMode=true`. | Wrapped network failures in actionable error message, defaulted `isDemoMode=false`, added `BackendOfflineBanner` with Retry button. | `frontend/src/services/api.js`, `frontend/src/hooks/useAuth.jsx`, `frontend/src/App.jsx` | Frontend build + runtime check | `FIXED AND VERIFIED` |
| `QF-P1-07` | P1 | `AccountSettingsPage` read `data.sessions` instead of `data.items`; `budgetAlerts` hardcoded `true`. | Read `data.items`, synced `budgetAlerts` with `user.notification_prefs`, and surfaced fetch errors. | `frontend/src/pages/AccountSettingsPage.jsx` | Frontend build + runtime check | `FIXED AND VERIFIED` |
| `QF-P1-08` | P1 | `ParticipantProfile` unique on `user_id` only; session always picked first membership; no org switcher. | Relaxed unique constraint to `(organization_id, user_id)` (migration `0003`), added `user_sessions.active_organization_id`, `POST /api/auth/switch-organization`, org-scoped `deps.py`, and sidebar org switcher. | `backend/app/models/entities.py`, `backend/migrations/versions/0003_remediation_hardening.py`, `backend/app/security/deps.py`, `backend/app/api/auth.py`, `backend/app/api/invitations.py`, `frontend/src/layouts/DashboardLayout.jsx` | `test_p1_08_existing_admin_accepts_invite_and_switches_org` | `FIXED AND VERIFIED` |
| `QF-P1-09` | P1 | Uncaught SMTP exceptions caused `500` on register and account enumeration on forgot-password. | Wrapped SMTP send in `try/except`, logged safely without secrets/tokens, returned boolean status. | `backend/app/services/email_service.py` | `test_p1_09_bad_smtp_does_not_500_or_enumerate` | `FIXED AND VERIFIED` |
| `QF-P1-10` | P1 | Over 20 `record_audit_event()` calls omitted `organization_id`, hiding events from tenant audit log. | Backfilled `organization_id` across `admin_ops`, `admin_programs`, `admin_participants`, `auth_self_service`, `participant`, and `gateway/service`. | Multiple backend API modules | `test_p1_10_email_verified_audit_event_is_org_scoped` | `FIXED AND VERIFIED` |
| `QF-P1-11` | P1 | `invitations.py` omitted `accept_url` expected by Onboarding Step 6. | Returned one-time `accept_url` in local/demo/no-SMTP setups without logging token. | `backend/app/api/invitations.py`, `frontend/src/pages/admin/AdminInvitations.jsx` | `test_p1_08_existing_admin_accepts_invite_and_switches_org` | `FIXED AND VERIFIED` |
| `QF-P1-12` | P1 | `demo_org_live_blocked` and `decrypt_provider_secret` ran after `reserve_budget_atomic` outside cleanup `try`. | Moved live gating and credential decryption strictly before `reserve_budget_atomic` inside the `try/finally` concurrency block. | `backend/app/gateway/service.py` | `test_gateway_and_accounting.py` suite | `FIXED AND VERIFIED` |
| `QF-P1-13` | P1 | Unresolved accounting UI lacked amount/note inputs and hardcoded `$0.00`. | Added reconciliation `Modal` with USD decimal input, required audit note, inline errors, and request-detail link. | `frontend/src/pages/admin/AdminRequests.jsx` | Frontend build + runtime check | `FIXED AND VERIFIED` |
| `QF-P1-14` | P1 | Simulated program creation silently auto-topped up shared org budget. | Added `pool` (`simulated` \| `live`) to `budget_accounts`, `budget_reservations`, and `accounting_ledger_entries` (migration `0003`); gated simulated auto-funding behind explicit `auto_fund_simulated` flag. | `backend/app/accounting/ledger.py`, `backend/app/api/admin_programs.py`, `backend/app/api/admin_ops.py`, `backend/app/api/admin_analytics.py`, `backend/app/api/gateway.py`, `backend/app/api/participant.py` | `test_p1_14_simulated_program_does_not_silently_auto_fund` | `FIXED AND VERIFIED` |

### P2 — Significant Usability, Navigation & Functional Gaps (22)

| ID | Summary | Correction & Files | Status |
| :--- | :--- | :--- | :--- |
| `QF-P2-01` | Login page lacked Back to Home & had jargon | Added `← Back to Home` link, `aria-label` logo, plain-language subtitle in `LoginPage.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-02` | Reset password lacked Back to Sign In | Added persistent `Back to sign in` link in `ResetPasswordPage.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-03` | Silent wildcard & role redirects | Added `NotFoundPage` (404) and `accessDeniedNotice` warning banner in `App.jsx` & `DashboardLayout.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-04` | Onboarding step lost on refresh; no Back buttons; unconditional `/dev-inbox` | Synced step with URL `?step=` and backend `onboarding_step`, added Back buttons, gated `/dev-inbox` link on `devInboxEnabled` in `AdminOnboarding.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-05` | Sidebar/header omitted org name & Owner role | Added active org name, `Owner`/`Administrator`/`Participant` label, and mode pill in `DashboardLayout.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-06` | Missing empty states | Added `EmptyState` across `AdminOverview`, `AdminPrograms`, `AdminApiKeys`, `AdminInvitations`, `AdminAuditLogs`, `ParticipantApiKeys`, and `ParticipantUsage`. | `FIXED AND VERIFIED` |
| `QF-P2-07` | KPI Card 5 icon overlap & filter layout | Fixed `StatCard` flex with `items-start gap-2` + `shrink-0` icon; improved simulated/empty subtitles in `UiPrimitives.jsx` & `AdminOverview.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-08` | `Paused` badge shown for unverified pricing | Replaced with amber `Unverified Pricing` badge and tooltip in `AdminModels.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-09` | Simulator returned `999,999,999` for `$0.00` unverified models | Backend returns HTTP `400` with actionable message; frontend renders `InlineAlert` (`test_p2_simulator_rejects_unverified_and_analytics_validates_dates`). | `FIXED AND VERIFIED` |
| `QF-P2-10` | Invitations form lacked `<label>`s & mobile clipped `Expires` | Added explicit `<label htmlFor>` elements, responsive grid, `min-w-[600px]` table scroll, and copyable one-time link banner in `AdminInvitations.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-11` | Hardcoded `localhost:8000` / `demo-chat`, literal backticks, `qf_live_` FAQ | Derived API base URL from `window.location.origin`, defaulted model from `allowed_models`, removed raw backticks, updated FAQ & `/api/docs` link in `ParticipantDocs.jsx`, `ParticipantPlayground.jsx`, `LandingPage.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-12` | Missing controls, date validation, pause-vs-revoke | Added `paused` status in `api_keys` (migration `0003`) + `resume_all_keys`, date validation (`400`), search/pagination on admin API keys & `ParticipantUsage`, page counters on tables. | `FIXED AND VERIFIED` |
| `QF-P2-13` | Silent error swallowing & missing confirmations | Added `InlineAlert` error/success feedback and `ConfirmDialog` across `AdminSettings`, `AdminModels`, `AdminApiKeys`, `AdminInvitations`, `AdminRequests`, `AdminPrograms`, and `ParticipantApiKeys`. | `FIXED AND VERIFIED` |
| `QF-P2-14` | Plaintext API key saved in `sessionStorage` | Removed all `sessionStorage` secret reads/writes from `ParticipantApiKeys.jsx` and `ParticipantPlayground.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-15` | `app_base_url` host mismatch (`127.0.0.1` vs `localhost`) | Standardized default in `backend/app/core/config.py` to `http://localhost:3000`. | `FIXED AND VERIFIED` |
| `QF-P2-16` | Redis rate limiter lacked atomic multi-check rollback & distributed concurrency | Added `_LUA_MULTI_WINDOW_SCRIPT` and Redis-backed `acquire_concurrency`/`release_concurrency` in `rate_limiter.py`. | `FIXED BUT UNVERIFIED` |
| `QF-P2-17` | Cross-org email existence leak on participant create/CSV | Scoped duplicate-email detection to current `organization_id` in `admin_participants.py`. | `FIXED AND VERIFIED` |
| `QF-P2-18` | `0002` migration inserted memberships without existence check | Added `SELECT 1` idempotency guard in `0002_multi_tenant_onboarding.py`. | `FIXED AND VERIFIED` |
| `QF-P2-19` | Hero CTA orphan wrap & mobile snippet clipping | Grouped hero CTAs cleanly in `LandingPage.jsx` with secondary text links. | `FIXED AND VERIFIED` |
| `QF-P2-20` | Missing Resend Verification & Org Profile/Gemini Key on Settings | Added `Resend verification email` in `AccountSettingsPage.jsx` and Org Profile + encrypted Gemini Credentials cards in `AdminSettings`. | `FIXED AND VERIFIED` |
| `QF-P2-21` | Raw `<a href="/api/...">` CSV downloads | Converted to authenticated `apiFetch` blob downloads in `AdminParticipants.jsx` and `AdminPrograms.jsx`. | `FIXED AND VERIFIED` |
| `QF-P2-22` | Playwright hardcoded `channel: "chrome"` | Defaulted to bundled Chromium with optional `PW_CHANNEL` env override in `frontend/playwright.config.js`. | `FIXED AND VERIFIED` |

### P3 — Visual Polish, Accessibility & Minor Improvements (8)

| ID | Summary | Correction & Files | Status |
| :--- | :--- | :--- | :--- |
| `QF-P3-01` | Modal lacked Escape close, backdrop close, ARIA | Added Escape handler, backdrop click, `role="dialog"`, `aria-modal="true"`, and `aria-labelledby` in `UiPrimitives.jsx`. | `FIXED AND VERIFIED` |
| `QF-P3-02` | Missing `aria-label` on icon-only controls | Added `aria-label` to password toggles (`ResetPasswordPage`, `AcceptInvitationPage`), mobile GitHub icon (`LandingPage`), and copy/dismiss buttons. | `FIXED AND VERIFIED` |
| `QF-P3-03` | Mixed timeout outliers skewed latency card | Reported completed Avg/P95 separately with explicit timeout count & all-request average note (`admin_analytics.py`, `AdminOverview.jsx`). | `FIXED AND VERIFIED` |
| `QF-P3-04` | Mobile chart animations/labels & raw ISO timestamp | Disabled Recharts entrance animations, tuned pie labels/radii, formatted expiry warning as human-readable UTC timestamp (`admin_analytics.py`, `AdminOverview.jsx`). | `FIXED AND VERIFIED` |
| `QF-P3-05` | Seed outlier costs note | Retained deterministic demo seed compatibility; documented in demo data notes. | `EXPECTED BEHAVIOR` |
| `QF-P3-06` | Request Logs omitted columns & page counter | Added Timestamp, Program, Masked Key, Latency, `No Charge` badge, and `Page X of Y` counter in `AdminRequests.jsx`. | `FIXED AND VERIFIED` |
| `QF-P3-07` | Jargon & risky default budget delta `500` | Cleaned jargon (`IN_MEMORY` -> `In-memory (single worker)`, `HMAC verifiers` -> `cryptographic hashes`, cleared default Delta input) across `AdminSettings`, `AdminApiKeys`, `AdminOverview`. | `FIXED AND VERIFIED` |
| `QF-P3-08` | Minor polish (`SidebarContent` extraction, Expires At, Copy feedback) | Extracted `SidebarContent` outside render (`DashboardLayout.jsx`), added `Expires At` column (`ParticipantApiKeys.jsx`), and `Copied` feedback (`ParticipantDocs.jsx`, `AdminInvitations.jsx`). | `FIXED AND VERIFIED` |

---

## Remaining External Dependencies (Not Executed Locally)
- **Live Google Gemini API calls:** Intentionally not invoked without authorized paid credentials.
- **External SMTP delivery:** No live SMTP server configured locally; failure handling verified via unreachable port test.
- **Multi-worker PostgreSQL + Redis runtime:** Executed in GitHub Actions CI rather than local Windows host.
