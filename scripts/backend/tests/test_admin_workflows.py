"""Tests for Admin workflows, CSV import/export, simulator, and end-to-end demo journey."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient

from tests.conftest import login_as_admin, login_as_participant


def test_admin_analytics_and_simulator(client: TestClient) -> None:
    admin_csrf = login_as_admin(client)
    ov = client.get("/api/admin/analytics/overview?days=30")
    assert ov.status_code == 200
    data = ov.json()
    assert data["kpis"]["total_participants"] >= 50
    assert data["kpis"]["total_requests"] >= 100
    assert len(data["charts"]["requests_over_time"]) > 0
    assert len(data["charts"]["model_distribution"]) > 0

    sim = client.post(
        "/api/admin/budget-simulator",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "total_budget_usd": 500.0,
            "participant_count": 50,
            "duration_days": 2,
            "requests_per_participant": 100,
            "avg_input_tokens": 500,
            "avg_output_tokens": 300,
            "model_id": "demo-chat",
        },
    )
    assert sim.status_code == 200
    assert sim.json()["suggested_participant_allocation_usd"] == "10.00"
    assert sim.json()["is_sufficient"] is True


def test_csv_validation_import_and_formula_safe_export(client: TestClient) -> None:
    admin_csrf = login_as_admin(client)

    csv_content = (
        "name,email,program,budget,expiry_date\n"
        "=cmd|'/C calc'!A0,formula.user@example.edu,AI Developer Talent Hunt,12.50,2027-02-01\n"
        "Bad Email,not-an-email,AI Developer Talent Hunt,10.00,2027-02-01\n"
        "Dup User,maya.patel@demo.quotaforge.local,AI Developer Talent Hunt,10.00,2027-02-01\n"
    )
    preview = client.post(
        "/api/admin/participants/csv-preview",
        headers={"X-CSRF-Token": admin_csrf},
        files={"file": ("participants.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert preview.status_code == 200
    pdata = preview.json()
    assert pdata["valid_rows"] == 1
    assert pdata["invalid_rows"] == 2

    valid_rows = [
        {
            "name": r["name"],
            "email": r["email"],
            "program": r["program"],
            "budget": r["budget"],
            "expiry_date": r["expiry_date"],
        }
        for r in pdata["rows"]
        if r["valid"]
    ]
    imp = client.post(
        "/api/admin/participants/csv-import",
        headers={"X-CSRF-Token": admin_csrf},
        json={"rows": valid_rows},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 1

    # Export CSV must neutralize leading '=' formula injection
    exp = client.get("/api/admin/participants/export.csv")
    assert exp.status_code == 200
    assert "'=cmd" in exp.text


def test_complete_nine_step_demo_evaluation_journey(client: TestClient) -> None:
    """Verify the exact 9-step evaluation journey from Section 23."""
    # 1. Participant views current balance
    p_csrf = login_as_participant(client)
    ov1 = client.get("/api/participant/overview").json()
    bal_before = ov1["budget"]["available_micros"]

    # 2. Generate a key
    k_resp = client.post(
        "/api/participant/api-keys",
        headers={"X-CSRF-Token": p_csrf},
        json={"name": "Journey Key"},
    )
    assert k_resp.status_code == 201
    key_id = k_resp.json()["id"]
    plaintext_key = k_resp.json()["plaintext_key"]

    # 3. Execute a playground request
    pg = client.post(
        "/api/participant/playground",
        headers={"X-CSRF-Token": p_csrf},
        json={
            "api_key": plaintext_key,
            "model": "demo-chat",
            "system_instruction": "You are helpful.",
            "user_message": "Explain quota enforcement.",
            "temperature": 0.5,
            "max_tokens": 120,
        },
    )
    assert pg.status_code == 200
    req_id = pg.json()["quotaforge"]["request_id"]

    # 4. Observe remaining balance decrease
    ov2 = client.get("/api/participant/overview").json()
    assert ov2["budget"]["available_micros"] < bal_before

    # 5. View request details in participant history
    p_reqs = client.get("/api/participant/requests").json()
    assert any(r["request_id"] == req_id for r in p_reqs["items"])

    # 6. Switch to admin demonstration role
    a_csrf = login_as_admin(client)

    # 7. Observe the same request in admin analytics / logs
    a_req = client.get(f"/api/admin/requests/{req_id}")
    assert a_req.status_code == 200
    assert a_req.json()["request_id"] == req_id

    # 8. Revoke the key
    rev = client.post(
        f"/api/admin/api-keys/{key_id}/revoke",
        headers={"X-CSRF-Token": a_csrf},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"

    # 9. Confirm subsequent requests are rejected
    rejected = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {plaintext_key}"},
        json={"model": "demo-chat", "messages": [{"role": "user", "content": "Retry"}], "max_tokens": 64},
    )
    assert rejected.status_code == 401
