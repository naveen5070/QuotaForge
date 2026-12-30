"""Regression tests for Batch 1 P0 security & data-integrity audit findings."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.database.seed import seed_demo_database
from app.models import Organization, OrganizationModelOverride, User
from app.providers.base import ChatMessage, NormalizedChatRequest, ProviderError
from app.providers.gemini_provider import GeminiProvider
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


def test_p0_01_demo_reset_preserves_registered_organizations(client: SyncASGIClient, db_session) -> None:
    """QF-P0-01: Demo data reset must only affect is_demo=True organizations."""
    reg = _register_org(client, email="real.owner@example.org", org_name="Real Safe Org")
    real_org_id = reg["user"]["organization"]["id"]

    # Registered non-demo owner cannot trigger demo reset
    res_forbidden = client.post(
        "/api/admin/demo/reset",
        headers={"X-CSRF-Token": reg["csrf_token"]},
    )
    assert res_forbidden.status_code == 403

    # Demo admin resets demo org
    admin_csrf = login_as_admin(client)
    res_ok = client.post("/api/admin/demo/reset", headers={"X-CSRF-Token": admin_csrf})
    assert res_ok.status_code == 200

    # Real org and its owner MUST still exist and be able to sign in
    db_session.expire_all()
    real_org = db_session.get(Organization, real_org_id)
    assert real_org is not None
    assert real_org.is_demo is False
    real_owner = db_session.scalar(select(User).where(User.email == "real.owner@example.org"))
    assert real_owner is not None

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "real.owner@example.org", "password": "StrongPass1!"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["organization"]["id"] == real_org_id


def test_p0_01_seed_force_reset_keeps_global_catalog_and_non_demo_orgs(db_session) -> None:
    """QF-P0-01: Direct seed_demo_database(force_reset=True) preserves non-demo orgs."""
    non_demo = Organization(
        name="Kept Org",
        slug="kept-org-direct",
        is_demo=False,
        operating_mode="simulated",
    )
    db_session.add(non_demo)
    db_session.commit()
    kept_id = non_demo.id

    seed_demo_database(db_session, force_reset=True)
    db_session.expire_all()
    assert db_session.get(Organization, kept_id) is not None
    demo_orgs = db_session.scalars(select(Organization).where(Organization.is_demo == True)).all()  # noqa: E712
    assert len(demo_orgs) == 1


def test_p0_02_tenant_admin_cannot_mutate_global_models_or_pricing(client: SyncASGIClient, db_session) -> None:
    """QF-P0-02: Tenant admins get 403 on global catalog/pricing; org overrides stay isolated."""
    reg2 = _register_org(client, email="tenant2@example.org", org_name="Tenant Two")
    csrf2 = reg2["csrf_token"]
    org2_id = reg2["user"]["organization"]["id"]

    # Attempting global model disable or global pricing change must fail 403
    r_global_patch = client.patch(
        "/api/admin/models/demo-fast",
        json={"is_enabled": False},
        headers={"X-CSRF-Token": csrf2},
    )
    assert r_global_patch.status_code == 403

    r_global_price = client.post(
        "/api/admin/models/demo-fast/pricing",
        json={
            "input_cost_per_million_usd": 0.0,
            "output_cost_per_million_usd": 0.0,
            "pricing_source": "Tampered",
            "is_verified": True,
        },
        headers={"X-CSRF-Token": csrf2},
    )
    assert r_global_price.status_code == 403

    # Tenant-scoped override succeeds and only affects Tenant Two
    r_ov = client.patch(
        "/api/admin/org-models/demo-fast",
        json={"is_enabled": False},
        headers={"X-CSRF-Token": csrf2},
    )
    assert r_ov.status_code == 200
    assert r_ov.json()["is_enabled"] is False
    ov = db_session.scalar(
        select(OrganizationModelOverride).where(
            OrganizationModelOverride.organization_id == org2_id,
            OrganizationModelOverride.model_id == "demo-fast",
        )
    )
    assert ov is not None and ov.is_enabled is False

    # Demo org (Org 1) still sees demo-fast as enabled
    login_as_admin(client)
    models_org1 = client.get("/api/admin/models").json()["items"]
    demo_fast_org1 = next(m for m in models_org1 if m["model_id"] == "demo-fast")
    assert demo_fast_org1["is_enabled"] is True


def test_p0_03_gemini_provider_does_not_fallback_to_host_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """QF-P0-03: Without explicit opt-in, GeminiProvider must never silently use host GEMINI_API_KEY."""
    monkeypatch.setenv("GEMINI_API_KEY", "sk-fake-host-secret-for-test-only")
    monkeypatch.setenv("ALLOW_HOST_GEMINI_KEY_FALLBACK", "false")
    get_settings.cache_clear()
    try:
        provider = GeminiProvider()
        req = NormalizedChatRequest(
            request_id="req_p0_03_test",
            model_id="gemini-2.5-flash",
            messages=[ChatMessage(role="user", content="hello")],
            max_tokens=16,
            temperature=0.0,
        )
        with pytest.raises(ProviderError) as exc_info:
            asyncio.run(provider.generate_chat_completion(req, api_key_override=None))
        assert exc_info.value.code == "provider_not_configured"
        assert exc_info.value.http_status == 503
    finally:
        get_settings.cache_clear()


def test_p0_04_dev_inbox_requires_auth_and_isolates_orgs(
    client: SyncASGIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QF-P0-04: Dev inbox is disabled by default, requires auth when enabled, and isolates tenants."""
    monkeypatch.setenv("ENABLE_DEV_EMAIL_INBOX", "false")
    monkeypatch.setenv("DEV_INBOX_ALLOW_UNAUTH", "false")
    get_settings.cache_clear()
    try:
        assert client.get("/api/auth/dev-inbox").status_code == 404

        monkeypatch.setenv("ENABLE_DEV_EMAIL_INBOX", "true")
        get_settings.cache_clear()
        # Anonymous request blocked
        assert client.get("/api/auth/dev-inbox").status_code == 401

        # Org A registers (gets session + verification email in dev inbox)
        _register_org(client, email="orga@example.org", org_name="Org Alpha")
        inbox_a = client.get("/api/auth/dev-inbox")
        assert inbox_a.status_code == 200
        assert all(m["to_email"] == "orga@example.org" for m in inbox_a.json()["items"])

        # Org B registers and MUST NOT see Org A's emails
        _register_org(client, email="orgb@example.org", org_name="Org Beta")
        inbox_b = client.get("/api/auth/dev-inbox")
        assert inbox_b.status_code == 200
        emails_b = {m["to_email"] for m in inbox_b.json()["items"]}
        assert "orgb@example.org" in emails_b
        assert "orga@example.org" not in emails_b

        # Explicit cross-org query returns empty
        cross = client.get("/api/auth/dev-inbox?email=orga@example.org")
        assert cross.status_code == 200
        assert cross.json()["items"] == []

        # Disabled unconditionally in production
        monkeypatch.setenv("APP_ENV", "production")
        get_settings.cache_clear()
        assert client.get("/api/auth/dev-inbox").status_code == 404
    finally:
        monkeypatch.setenv("APP_ENV", "demo")
        get_settings.cache_clear()
