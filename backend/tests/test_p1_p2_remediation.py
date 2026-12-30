"""Regression tests for P1, P2, and P3 audit remediation findings."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.core.config import get_settings
from app.core.time import utcnow
from app.models import OrganizationMembership, ParticipantProfile
from tests.conftest import SyncASGIClient, login_as_admin


def _register_org(client: SyncASGIClient, *, email: str, org_name: str, password: str = "StrongPass1!") -> dict:
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Owner of {org_name}",
            "email": email,
            "organization_name": org_name,
            "password": password,
            "confirm_password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_p1_08_existing_admin_accepts_invite_and_switches_org(
    client: SyncASGIClient, db_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QF-P1-08: Existing admin invited to Org 2 as participant gets a profile, budget, and org switch."""
    monkeypatch.setenv("ENABLE_DEV_EMAIL_INBOX", "true")
    get_settings.cache_clear()
    try:
        reg1 = _register_org(client, email="multi.user@example.org", org_name="Org One")
        org1_id = reg1["user"]["organization"]["id"]

        reg2 = _register_org(client, email="org2.owner@example.org", org_name="Org Two")
        csrf2 = reg2["csrf_token"]
        org2_id = reg2["user"]["organization"]["id"]

        prog2 = client.post(
            "/api/admin/programs",
            headers={"X-CSRF-Token": csrf2},
            json={
                "name": "Cross Org Program",
                "description": "Test",
                "starts_at": (utcnow() - timedelta(hours=1)).isoformat(),
                "ends_at": (utcnow() + timedelta(days=7)).isoformat(),
                "total_budget_usd": 20.0,
                "default_participant_budget_usd": 5.0,
                "allowed_models": ["demo-chat"],
                "auto_fund_simulated": True,
            },
        )
        assert prog2.status_code == 201, prog2.text
        prog2_id = prog2.json()["id"]

        inv = client.post(
            "/api/admin/invitations",
            headers={"X-CSRF-Token": csrf2},
            json={
                "email": "multi.user@example.org",
                "program_id": prog2_id,
                "budget_usd": 5.0,
                "expires_in_days": 5,
            },
        )
        assert inv.status_code == 201, inv.text
        accept_url = inv.json().get("accept_url")
        assert accept_url, "QF-P1-11: accept_url must be returned in local/demo mode"
        token = accept_url.split("token=")[-1].strip()

        accept = client.post(
            "/api/invitations/accept",
            json={"token": token, "full_name": "Multi User", "password": "StrongPass1!"},
        )
        assert accept.status_code == 200, accept.text
        data = accept.json()
        assert data["user"]["organization"]["id"] == org2_id
        assert data["user"]["role"] == "participant"
        assert len(data["user"]["memberships"]) == 2

        # Switch back to Org 1 as owner/admin
        sw = client.post(
            "/api/auth/switch-organization",
            headers={"X-CSRF-Token": data["csrf_token"]},
            json={"organization_id": org1_id},
        )
        assert sw.status_code == 200
        assert sw.json()["user"]["organization"]["id"] == org1_id
        assert sw.json()["user"]["role"] == "admin"

        # Confirm participant profile was created specifically for Org 2
        mems = db_session.query(OrganizationMembership).all()
        assert any(m.organization_id == org2_id and m.role == "participant" for m in mems)
        profs = db_session.query(ParticipantProfile).filter_by(organization_id=org2_id).all()
        assert len(profs) == 1
    finally:
        get_settings.cache_clear()


def test_p1_09_bad_smtp_does_not_500_or_enumerate(
    client: SyncASGIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QF-P1-09: Invalid SMTP settings never cause 500 or account enumeration."""
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1")  # unreachable port
    monkeypatch.setenv("ENABLE_DEV_EMAIL_INBOX", "false")
    get_settings.cache_clear()
    try:
        reg = _register_org(client, email="smtp.test@example.org", org_name="SMTP Test Org")
        assert reg["user"]["email"] == "smtp.test@example.org"

        r_unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.org"})
        r_known = client.post("/api/auth/forgot-password", json={"email": "smtp.test@example.org"})
        assert r_unknown.status_code == 200
        assert r_known.status_code == 200
        assert r_unknown.json() == r_known.json()
    finally:
        get_settings.cache_clear()


def test_p1_10_email_verified_audit_event_is_org_scoped(
    client: SyncASGIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QF-P1-10: auth.email_verified carries organization_id and shows in /api/admin/audit-logs."""
    monkeypatch.setenv("ENABLE_DEV_EMAIL_INBOX", "true")
    get_settings.cache_clear()
    try:
        reg = _register_org(client, email="audit.verify@example.org", org_name="Audit Verify Org")
        inbox = client.get("/api/auth/dev-inbox?email=audit.verify@example.org")
        assert inbox.status_code == 200
        verify_url = inbox.json()["items"][0]["action_url"]
        token = verify_url.split("token=")[-1].strip()

        v = client.post("/api/auth/verify-email", json={"token": token})
        assert v.status_code == 200

        logs = client.get("/api/admin/audit-logs")
        assert logs.status_code == 200
        actions = {e["action"] for e in logs.json()["items"]}
        assert "auth.email_verified" in actions
        assert reg["user"]["organization"]["id"] > 0
    finally:
        get_settings.cache_clear()


def test_p1_14_simulated_program_does_not_silently_auto_fund(client: SyncASGIClient) -> None:
    """QF-P1-14: Creating a simulated program without auto_fund_simulated leaves org budget at $0."""
    reg = _register_org(client, email="nofund@example.org", org_name="No Auto Fund Org")
    csrf = reg["csrf_token"]

    prog = client.post(
        "/api/admin/programs",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Zero Auto Fund",
            "description": "Test",
            "starts_at": (utcnow() - timedelta(hours=1)).isoformat(),
            "ends_at": (utcnow() + timedelta(days=7)).isoformat(),
            "total_budget_usd": 25.0,
            "default_participant_budget_usd": 5.0,
            "allowed_models": ["demo-chat"],
        },
    )
    assert prog.status_code == 201
    settings = client.get("/api/admin/settings").json()
    assert settings["organization"]["allocated_usd"] == "0.000000"


def test_p2_simulator_rejects_unverified_and_analytics_validates_dates(client: SyncASGIClient) -> None:
    """QF-P2-09 & QF-P2-12 & QF-P3-03: Simulator rejects $0 unverified; bad dates return 400; latency split."""
    login_as_admin(client)

    sim_bad = client.post(
        "/api/admin/budget-simulator",
        json={
            "total_budget_usd": 500,
            "participant_count": 50,
            "duration_days": 2,
            "requests_per_participant": 100,
            "avg_input_tokens": 500,
            "avg_output_tokens": 200,
            "model_id": "gemini-2.5-flash",
        },
    )
    assert sim_bad.status_code == 400

    bad_date = client.get("/api/admin/analytics/overview?start_date=not-a-date")
    assert bad_date.status_code == 400

    ov = client.get("/api/admin/analytics/overview")
    assert ov.status_code == 200
    kpis = ov.json()["kpis"]
    assert "completed_avg_latency_ms" in kpis
    assert "completed_p95_latency_ms" in kpis
    assert "timeout_count" in kpis
