"""Tests for authentication, sessions, RBAC, CSRF, and participant isolation."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.time import utcnow
from app.models import UserSession
from tests.conftest import login_as_admin, login_as_participant


def test_health_and_ready(client: TestClient) -> None:
    r1 = client.get("/health")
    assert r1.status_code == 200
    assert r1.json()["operating_mode"] == "demo"

    r2 = client.get("/ready")
    assert r2.status_code == 200
    assert r2.json()["status"] == "ready"


def test_password_login_and_invalid_credentials(client: TestClient) -> None:
    bad = client.post(
        "/api/auth/login",
        json={"email": "admin@quotaforge.local", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/auth/login",
        json={"email": "admin@quotaforge.local", "password": "DemoAdmin!2026"},
    )
    assert good.status_code == 200
    data = good.json()
    assert data["user"]["role"] == "admin"
    assert "csrf_token" in data


def test_session_expiration_enforced(client: TestClient, test_db_session_factory) -> None:
    csrf = login_as_admin(client)
    assert client.get("/api/auth/me").status_code == 200

    with test_db_session_factory() as db:
        sess = db.scalar(select(UserSession).order_by(UserSession.id.desc()))
        assert sess is not None
        sess.expires_at = utcnow() - timedelta(minutes=5)
        db.commit()

    expired = client.get("/api/auth/me")
    assert expired.status_code == 401
    assert csrf


def test_csrf_required_on_mutations(client: TestClient) -> None:
    csrf = login_as_admin(client)
    no_csrf = client.post("/api/auth/logout")
    assert no_csrf.status_code == 403

    with_csrf = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert with_csrf.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_participant_ownership_and_admin_isolation(client: TestClient) -> None:
    p_csrf = login_as_participant(client)

    # Participant cannot access admin endpoints
    assert client.get("/api/admin/analytics/overview").status_code == 403
    assert client.get("/api/admin/participants").status_code == 403
    assert client.post(
        "/api/admin/demo/reset", headers={"X-CSRF-Token": p_csrf}
    ).status_code == 403

    # Participant can access their own overview
    ov = client.get("/api/participant/overview")
    assert ov.status_code == 200
    assert ov.json()["participant"]["email"] == "maya.patel@demo.quotaforge.local"
