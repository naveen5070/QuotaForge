"""Tests for organization registration, email verification, password reset, invitations, isolation, and migrations."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.time import utcnow
from app.database.session import Base, _configure_sqlite_pragma, get_db
from app.main import create_app
from app.models import (
    AuthActionToken,
    BudgetAccount,
    Invitation,
    LocalEmailMessage,
    Organization,
    ProviderCredential,
)
from app.security.tokens import hash_session_token
from tests.conftest import SyncASGIClient


def _extract_token_from_url(url: str) -> str:
    return url.split("token=")[-1].strip()


def _make_empty_client(tmp_path: Path, name: str = "empty.db") -> tuple[SyncASGIClient, sessionmaker]:
    os.environ["ENABLE_DEV_EMAIL_INBOX"] = "true"
    os.environ["DEV_INBOX_ALLOW_UNAUTH"] = "true"
    get_settings.cache_clear()
    db_file = tmp_path / name
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
    event.listen(engine, "connect", _configure_sqlite_pragma)
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from app.database.seed import ensure_models_and_pricing

    with SessionFactory() as db:
        ensure_models_and_pricing(db)

    app = create_app()

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return SyncASGIClient(app), SessionFactory


def test_organization_registration_verification_and_password_reset(tmp_path: Path):
    client, SessionFactory = _make_empty_client(tmp_path, "reg.db")
    try:
        # Weak password rejected
        bad_pw = client.post(
            "/api/auth/register",
            json={
                "full_name": "Alex Rivera",
                "email": "alex@acme-ai.org",
                "organization_name": "Acme AI Lab",
                "password": "short",
                "confirm_password": "short",
            },
        )
        assert bad_pw.status_code == 422

        # Valid registration creates org + owner atomically with zero free credits
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Alex Rivera",
                "email": "Alex@Acme-AI.org",
                "organization_name": "Acme AI Lab",
                "password": "StrongPassword!123",
                "confirm_password": "StrongPassword!123",
            },
        )
        assert reg.status_code in (200, 201), reg.text
        reg_data = reg.json()
        assert reg_data["user"]["email"] == "alex@acme-ai.org"
        assert reg_data["user"]["role"] == "admin"
        assert reg_data["user"]["organization"]["membership_role"] == "owner"
        assert reg_data["user"]["email_verified"] is False
        assert reg_data["user"]["organization"]["is_demo"] is False

        # Duplicate registration rejected
        dup = client.post(
            "/api/auth/register",
            json={
                "full_name": "Alex Two",
                "email": "alex@acme-ai.org",
                "organization_name": "Another Org",
                "password": "StrongPassword!123",
                "confirm_password": "StrongPassword!123",
            },
        )
        assert dup.status_code == 409

        # Zero real provider credits allocated
        with SessionFactory() as db:
            org = db.scalar(select(Organization).where(Organization.name == "Acme AI Lab"))
            assert org is not None
            org_acct = db.scalar(
                select(BudgetAccount).where(
                    BudgetAccount.scope_type == "organization",
                    BudgetAccount.scope_id == org.id,
                )
            )
            assert org_acct is None or org_acct.allocated_micros == 0

        # Check local dev inbox for verification email
        inbox = client.get("/api/auth/dev-inbox?email=alex@acme-ai.org")
        assert inbox.status_code == 200
        msgs = inbox.json()["items"]
        verify_msg = next(m for m in msgs if m["category"] == "verification")
        verify_token = _extract_token_from_url(verify_msg["action_url"])

        # Verify email succeeds once and cannot be reused
        v_ok = client.post("/api/auth/verify-email", json={"token": verify_token})
        assert v_ok.status_code == 200
        v_reuse = client.post("/api/auth/verify-email", json={"token": verify_token})
        assert v_reuse.status_code == 400

        # Expired verification token rejected
        with SessionFactory() as db:
            raw_exp = "expired-verify-token-123"
            db.add(
                AuthActionToken(
                    user_id=reg_data["user"]["id"],
                    purpose="email_verify",
                    token_hash=hash_session_token(raw_exp),
                    expires_at=utcnow() - timedelta(minutes=5),
                )
            )
            db.commit()
        v_exp = client.post("/api/auth/verify-email", json={"token": "expired-verify-token-123"})
        assert v_exp.status_code == 400

        # Forgot password returns generic message even for unknown email
        fp_unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
        assert fp_unknown.status_code == 200
        fp_known = client.post("/api/auth/forgot-password", json={"email": "alex@acme-ai.org"})
        assert fp_known.status_code == 200
        assert fp_unknown.json()["message"] == fp_known.json()["message"]

        # Extract reset token from dev inbox and reset password
        inbox2 = client.get("/api/auth/dev-inbox?email=alex@acme-ai.org")
        reset_msg = next(m for m in inbox2.json()["items"] if m["category"] == "password_reset")
        reset_token = _extract_token_from_url(reset_msg["action_url"])

        rp = client.post(
            "/api/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": "NewStrongPassword!456",
                "confirm_password": "NewStrongPassword!456",
            },
        )
        assert rp.status_code == 200

        # Reset token cannot be reused
        rp_reuse = client.post(
            "/api/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": "AnotherPassword!789",
                "confirm_password": "AnotherPassword!789",
            },
        )
        assert rp_reuse.status_code == 400

        # Old session was invalidated on password reset
        sess_after = client.get("/api/auth/session")
        assert sess_after.json()["authenticated"] is False

        # Old password fails, new password works
        old_login = client.post(
            "/api/auth/login",
            json={"email": "alex@acme-ai.org", "password": "StrongPassword!123"},
        )
        assert old_login.status_code == 401
        new_login = client.post(
            "/api/auth/login",
            json={"email": "alex@acme-ai.org", "password": "NewStrongPassword!456"},
        )
        assert new_login.status_code == 200
    finally:
        client.close()


def test_cross_organization_isolation_and_encrypted_provider_credentials(tmp_path: Path):
    client_a, SessionFactory = _make_empty_client(tmp_path, "iso.db")
    app_b = create_app()

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app_b.dependency_overrides[get_db] = override_get_db
    client_b = SyncASGIClient(app_b)

    try:
        # Register Org A
        reg_a = client_a.post(
            "/api/auth/register",
            json={
                "full_name": "Org A Owner",
                "email": "owner-a@orga.org",
                "organization_name": "Org Alpha",
                "password": "AlphaPassword!123",
                "confirm_password": "AlphaPassword!123",
            },
        )
        assert reg_a.status_code in (200, 201)
        csrf_a = reg_a.json()["csrf_token"]

        # Register Org B
        reg_b = client_b.post(
            "/api/auth/register",
            json={
                "full_name": "Org B Owner",
                "email": "owner-b@orgb.org",
                "organization_name": "Org Beta",
                "password": "BetaPassword!123",
                "confirm_password": "BetaPassword!123",
            },
        )
        assert reg_b.status_code in (200, 201)
        csrf_b = reg_b.json()["csrf_token"]

        # Org A saves an encrypted Gemini credential
        secret_key = "AIzaFakeTestSecretKeyForUnitTest98765"
        cred_res = client_a.post(
            "/api/admin/onboarding/provider",
            headers={"X-CSRF-Token": csrf_a},
            json={"provider": "gemini", "api_key": secret_key, "default_model": "gemini-2.5-flash"},
        )
        assert cred_res.status_code == 200
        assert secret_key not in cred_res.text

        with SessionFactory() as db:
            stored = db.scalar(select(ProviderCredential))
            assert stored is not None
            assert secret_key not in stored.encrypted_api_key

        # Org B onboarding must NOT see Org A's provider credential
        ob_b = client_b.get("/api/admin/onboarding")
        assert ob_b.status_code == 200
        assert ob_b.json()["provider_credential"]["configured"] is False

        # Org A creates a program & invitation
        prog_a = client_a.post(
            "/api/admin/programs",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "name": "Alpha Hackathon",
                "description": "Private to Alpha",
                "starts_at": (utcnow() - timedelta(hours=1)).isoformat(),
                "ends_at": (utcnow() + timedelta(days=7)).isoformat(),
                "total_budget_usd": 20.0,
                "default_participant_budget_usd": 2.0,
                "allowed_models": ["demo-chat"],
                "rpm_limit": 30,
                "tpm_limit": 60000,
                "max_output_tokens": 512,
                "max_daily_cost_usd": 10.0,
                "auto_fund_simulated": True,
            },
        )
        assert prog_a.status_code in (200, 201)
        prog_a_id = prog_a.json()["id"]

        inv_a = client_a.post(
            "/api/admin/invitations",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "email": "student@alpha.edu",
                "program_id": prog_a_id,
                "budget_usd": 2.0,
                "expires_in_days": 5,
            },
        )
        assert inv_a.status_code in (200, 201)
        inv_a_id = inv_a.json()["id"]

        # Org B cannot list, view, pause, or invite into Org A's program or invitation
        assert client_b.get("/api/admin/programs").json()["items"] == []
        assert client_b.get(f"/api/admin/programs/{prog_a_id}").status_code == 404
        assert (
            client_b.post(
                f"/api/admin/programs/{prog_a_id}/pause",
                headers={"X-CSRF-Token": csrf_b},
            ).status_code
            == 404
        )
        assert client_b.get("/api/admin/invitations").json()["items"] == []
        assert (
            client_b.post(
                f"/api/admin/invitations/{inv_a_id}/revoke",
                headers={"X-CSRF-Token": csrf_b},
            ).status_code
            == 404
        )
        assert client_b.get("/api/admin/participants").json()["items"] == []
        assert client_b.get("/api/admin/analytics/overview").json()["kpis"]["total_requests"] == 0
    finally:
        client_a.close()
        client_b.close()


def test_invitation_acceptance_gateway_request_and_isolation(tmp_path: Path):
    client_admin, SessionFactory = _make_empty_client(tmp_path, "invite.db")
    app_part = create_app()

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app_part.dependency_overrides[get_db] = override_get_db
    client_part = SyncASGIClient(app_part)

    try:
        reg = client_admin.post(
            "/api/auth/register",
            json={
                "full_name": "Bootcamp Lead",
                "email": "lead@bootcamp.org",
                "organization_name": "Bootcamp Org",
                "password": "BootcampPassword!123",
                "confirm_password": "BootcampPassword!123",
            },
        )
        assert reg.status_code in (200, 201)
        csrf_admin = reg.json()["csrf_token"]

        prog = client_admin.post(
            "/api/admin/programs",
            headers={"X-CSRF-Token": csrf_admin},
            json={
                "name": "Cohort 2026",
                "description": "Simulated cohort",
                "starts_at": (utcnow() - timedelta(hours=1)).isoformat(),
                "ends_at": (utcnow() + timedelta(days=7)).isoformat(),
                "total_budget_usd": 15.0,
                "default_participant_budget_usd": 3.0,
                "allowed_models": ["demo-chat"],
                "rpm_limit": 30,
                "tpm_limit": 60000,
                "max_output_tokens": 512,
                "max_daily_cost_usd": 10.0,
                "auto_fund_simulated": True,
            },
        )
        assert prog.status_code in (200, 201)
        prog_id = prog.json()["id"]

        inv = client_admin.post(
            "/api/admin/invitations",
            headers={"X-CSRF-Token": csrf_admin},
            json={
                "email": "maya@student.edu",
                "program_id": prog_id,
                "budget_usd": 3.0,
                "expires_in_days": 5,
            },
        )
        assert inv.status_code in (200, 201)
        inv_id = inv.json()["id"]
        inv_inbox = client_admin.get("/api/auth/dev-inbox?email=maya@student.edu")
        assert inv_inbox.status_code == 200
        inv_msg = next(m for m in inv_inbox.json()["items"] if m["category"] == "invitation")
        token = _extract_token_from_url(inv_msg["action_url"])

        # Preview works
        prev = client_part.get(f"/api/invitations/preview?token={token}")
        assert prev.status_code == 200
        assert prev.json()["organization_name"] == "Bootcamp Org"
        assert prev.json()["program_name"] == "Cohort 2026"

        # Accept invitation
        acc = client_part.post(
            "/api/invitations/accept",
            json={
                "token": token,
                "full_name": "Maya Lin",
                "password": "MayaPassword!123",
            },
        )
        assert acc.status_code == 200
        csrf_part = acc.json()["csrf_token"]

        # Duplicate acceptance rejected
        dup_acc = client_part.post(
            "/api/invitations/accept",
            json={"token": token, "full_name": "Maya Lin", "password": "MayaPassword!123"},
        )
        assert dup_acc.status_code == 400

        # Participant cannot access admin endpoints
        assert client_part.get("/api/admin/programs").status_code == 403

        # Participant creates API key and executes gateway completion
        key_res = client_part.post(
            "/api/participant/api-keys",
            headers={"X-CSRF-Token": csrf_part},
            json={"name": "Maya Key"},
        )
        assert key_res.status_code in (200, 201)
        raw_key = key_res.json()["plaintext_key"]

        gw_res = client_part.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {raw_key}"},
            json={
                "model": "demo-chat",
                "messages": [{"role": "user", "content": "Hello QuotaForge"}],
                "max_tokens": 64,
            },
        )
        assert gw_res.status_code == 200, gw_res.text
        req_id = gw_res.json()["quotaforge"]["request_id"]

        # Request appears in Org's admin request logs
        logs = client_admin.get("/api/admin/requests")
        assert logs.status_code == 200
        assert any(r["request_id"] == req_id for r in logs.json()["items"])

        # Revoked and expired invitations are rejected
        inv2 = client_admin.post(
            "/api/admin/invitations",
            headers={"X-CSRF-Token": csrf_admin},
            json={
                "email": "revoked@student.edu",
                "program_id": prog_id,
                "budget_usd": 1.0,
                "expires_in_days": 5,
            },
        )
        inv2_inbox = client_admin.get("/api/auth/dev-inbox?email=revoked@student.edu")
        inv2_msg = next(m for m in inv2_inbox.json()["items"] if m["category"] == "invitation")
        tok2 = _extract_token_from_url(inv2_msg["action_url"])
        rev_res = client_admin.post(
            f"/api/admin/invitations/{inv2.json()['id']}/revoke",
            headers={"X-CSRF-Token": csrf_admin},
        )
        assert rev_res.status_code == 200
        assert (
            client_part.post(
                "/api/invitations/accept",
                json={"token": tok2, "full_name": "Revoked User", "password": "Password!1234"},
            ).status_code
            == 400
        )

        with SessionFactory() as db:
            inv_row = db.get(Invitation, inv_id)
            assert inv_row is not None and inv_row.status == "accepted"
            assert db.scalar(select(LocalEmailMessage).where(LocalEmailMessage.to_email == "maya@student.edu")) is not None
    finally:
        client_admin.close()
        client_part.close()


def test_alembic_migrations_empty_and_upgrade_from_0001(tmp_path: Path):
    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["SKIP_STARTUP_INIT"] = "1"

    # 1. Empty DB upgrade to head
    empty_db = tmp_path / "alembic_empty.db"
    env["DATABASE_URL"] = f"sqlite:///{empty_db}"
    r1 = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r1.returncode == 0, r1.stderr

    # 2. Simulate a legacy 0001 SQLite database (without 0002 columns/tables) and upgrade -> head
    upg_db = tmp_path / "alembic_upgrade.db"
    env["DATABASE_URL"] = f"sqlite:///{upg_db}"
    engine = create_engine(f"sqlite:///{upg_db}", future=True)
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO alembic_version (version_num) VALUES ('0001_initial_schema')")
        conn.exec_driver_sql(
            "CREATE TABLE organizations (id INTEGER PRIMARY KEY, name VARCHAR(160) NOT NULL, slug VARCHAR(160) NOT NULL, currency VARCHAR(8) NOT NULL, created_at DATETIME NOT NULL)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255) NOT NULL, name VARCHAR(120) NOT NULL, password_hash VARCHAR(255) NOT NULL, role VARCHAR(32) NOT NULL, is_active BOOLEAN NOT NULL, created_at DATETIME NOT NULL)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE participant_profiles (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, organization_id INTEGER NOT NULL, created_at DATETIME NOT NULL)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE audit_events (id INTEGER PRIMARY KEY, action VARCHAR(80) NOT NULL, created_at DATETIME NOT NULL)"
        )
        conn.exec_driver_sql(
            "INSERT INTO organizations (id, name, slug, currency, created_at) VALUES (1, 'Legacy Org', 'legacy-org', 'USD', '2026-01-01 00:00:00')"
        )
        conn.exec_driver_sql(
            "INSERT INTO users (id, email, name, password_hash, role, is_active, created_at) VALUES (1, 'legacy@org.com', 'Legacy Admin', 'hash', 'admin', 1, '2026-01-01 00:00:00')"
        )
    engine.dispose()

    r3 = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r3.returncode == 0, r3.stderr

    engine2 = create_engine(f"sqlite:///{upg_db}", future=True)
    with engine2.connect() as conn:
        org_row = conn.exec_driver_sql("SELECT name, operating_mode FROM organizations WHERE id = 1").fetchone()
        mem_row = conn.exec_driver_sql("SELECT organization_id, user_id, role FROM organization_memberships WHERE user_id = 1").fetchone()
        assert org_row is not None and org_row[0] == "Legacy Org"
        assert mem_row is not None and mem_row[0] == 1 and mem_row[2] == "owner"
    engine2.dispose()

    # Ensure settings cache isn't polluted
    get_settings.cache_clear()
