"""Tests for LLM Gateway, exact accounting, concurrency, rate limits, and Gemini adapter."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.accounting.ledger import (
    InsufficientBudgetError,
    available_micros,
    mark_reservation_unresolved,
    release_reservation,
    reserve_budget_atomic,
    settle_reservation,
)
from app.accounting.pricing import calculate_actual_cost_micros, estimate_reservation_micros
from app.core.time import utcnow
from app.models import (
    AccountingLedgerEntry,
    ApiKey,
    BudgetAccount,
    ModelCatalog,
    ModelPricingVersion,
    Program,
)
from app.providers.base import ChatMessage, NormalizedChatRequest, NormalizedUsage, ProviderError
from app.providers.gemini_provider import GeminiProvider
from tests.conftest import login_as_admin, login_as_participant


def _create_key_for_maya(client: TestClient) -> tuple[int, str]:
    csrf = login_as_participant(client)
    resp = client.post(
        "/api/participant/api-keys",
        json={"name": "Test Runner Key"},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["id"], data["plaintext_key"]


def test_gateway_full_lifecycle_and_balance_deduction(client: TestClient) -> None:
    key_id, api_key = _create_key_for_maya(client)

    bal_before = client.get("/v1/balance", headers={"Authorization": f"Bearer {api_key}"})
    assert bal_before.status_code == 200
    avail_before = bal_before.json()["available_micros"]

    models = client.get("/v1/models", headers={"Authorization": f"Bearer {api_key}"})
    assert models.status_code == 200
    model_ids = [m["id"] for m in models.json()["data"]]
    assert "demo-chat" in model_ids

    chat = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": "demo-chat",
            "messages": [{"role": "user", "content": "Explain retrieval augmented generation."}],
            "max_tokens": 128,
            "temperature": 0.5,
        },
    )
    assert chat.status_code == 200
    body = chat.json()
    assert body["quotaforge"]["is_simulated"] is True
    assert body["quotaforge"]["accounting_state"] == "settled"
    assert body["usage"]["prompt_tokens"] > 0
    assert body["usage"]["completion_tokens"] > 0
    assert body["quotaforge"]["estimated_cost_micros"] > 0
    assert body["quotaforge"]["remaining_balance_micros"] < avail_before

    usage = client.get("/v1/usage", headers={"Authorization": f"Bearer {api_key}"})
    assert usage.status_code == 200
    assert usage.json()["total_requests"] >= 1
    assert key_id > 0


def test_key_rotation_preserves_consumed_credits_and_revokes_old_key(client: TestClient) -> None:
    csrf = login_as_participant(client)
    resp = client.post(
        "/api/participant/api-keys",
        json={"name": "Rotate Me"},
        headers={"X-CSRF-Token": csrf},
    )
    old_id = resp.json()["id"]
    old_key = resp.json()["plaintext_key"]

    r1 = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {old_key}"},
        json={"model": "demo-chat", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 64},
    )
    assert r1.status_code == 200
    bal_after_first = r1.json()["quotaforge"]["remaining_balance_micros"]

    rot = client.post(
        f"/api/participant/api-keys/{old_id}/rotate",
        headers={"X-CSRF-Token": csrf},
    )
    assert rot.status_code == 200
    new_key = rot.json()["plaintext_key"]
    assert new_key != old_key

    # Old key must be rejected immediately
    rejected = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {old_key}"},
        json={"model": "demo-chat", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 64},
    )
    assert rejected.status_code == 401

    # New key works and sees the same remaining balance (rotation didn't reset credits)
    bal_new = client.get("/v1/balance", headers={"Authorization": f"Bearer {new_key}"})
    assert bal_new.status_code == 200
    assert bal_new.json()["available_micros"] == bal_after_first


def test_expired_key_and_revoked_key_rejected(client: TestClient, test_db_session_factory) -> None:
    key_id, api_key = _create_key_for_maya(client)
    with test_db_session_factory() as db:
        k = db.get(ApiKey, key_id)
        assert k is not None
        k.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    r = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": "demo-chat", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 32},
    )
    assert r.status_code == 401


def test_model_restrictions_and_program_pause_and_expiry(
    client: TestClient, test_db_session_factory
) -> None:
    admin_csrf = login_as_admin(client)
    # Create restricted program allowing only demo-fast
    prog_resp = client.post(
        "/api/admin/programs",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "name": "Restricted Sprint",
            "description": "Only demo-fast",
            "starts_at": (utcnow() - timedelta(hours=1)).isoformat(),
            "ends_at": (utcnow() + timedelta(days=2)).isoformat(),
            "total_budget_usd": 50.0,
            "default_participant_budget_usd": 5.0,
            "allowed_models": ["demo-fast"],
            "rpm_limit": 5,
            "tpm_limit": 50000,
            "max_output_tokens": 256,
        },
    )
    assert prog_resp.status_code == 201
    prog_id = prog_resp.json()["id"]

    part_resp = client.post(
        "/api/admin/participants",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "name": "Sprint User",
            "email": "sprint@example.edu",
            "program_id": prog_id,
            "budget_usd": 5.0,
            "generate_initial_key": True,
        },
    )
    assert part_resp.status_code == 201
    key = part_resp.json()["initial_plaintext_key"]

    # Disallowed model rejected
    bad_model = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "demo-reasoner", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64},
    )
    assert bad_model.status_code == 403

    # Allowed model succeeds
    ok = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "demo-fast", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64},
    )
    assert ok.status_code == 200

    # Pause program -> rejects
    assert client.post(
        f"/api/admin/programs/{prog_id}/pause", headers={"X-CSRF-Token": admin_csrf}
    ).status_code == 200
    paused = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "demo-fast", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64},
    )
    assert paused.status_code == 403

    # Resume and then expire by timestamp -> rejects even without scheduler
    assert client.post(
        f"/api/admin/programs/{prog_id}/resume", headers={"X-CSRF-Token": admin_csrf}
    ).status_code == 200
    with test_db_session_factory() as db:
        prog = db.get(Program, prog_id)
        assert prog is not None
        prog.ends_at = utcnow() - timedelta(seconds=10)
        db.commit()

    expired = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "demo-fast", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64},
    )
    assert expired.status_code == 403


def test_rate_limits_enforced(client: TestClient) -> None:
    admin_csrf = login_as_admin(client)
    prog_resp = client.post(
        "/api/admin/programs",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "name": "Tight RPM Program",
            "starts_at": (utcnow() - timedelta(hours=1)).isoformat(),
            "ends_at": (utcnow() + timedelta(days=1)).isoformat(),
            "total_budget_usd": 50.0,
            "default_participant_budget_usd": 5.0,
            "allowed_models": ["demo-fast"],
            "rpm_limit": 2,
            "tpm_limit": 50000,
            "max_output_tokens": 128,
        },
    )
    prog_id = prog_resp.json()["id"]
    p_resp = client.post(
        "/api/admin/participants",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "name": "RL User",
            "email": "rl@example.edu",
            "program_id": prog_id,
            "budget_usd": 5.0,
            "generate_initial_key": True,
        },
    )
    key = p_resp.json()["initial_plaintext_key"]

    for _ in range(2):
        r = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": "demo-fast", "messages": [{"role": "user", "content": "Ping"}], "max_tokens": 32},
        )
        assert r.status_code == 200

    limited = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "demo-fast", "messages": [{"role": "user", "content": "Ping"}], "max_tokens": 32},
    )
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_insufficient_budget_and_idempotency(client: TestClient) -> None:
    admin_csrf = login_as_admin(client)
    prog_id = client.get("/api/admin/programs").json()["items"][0]["id"]
    p_resp = client.post(
        "/api/admin/participants",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "name": "Tiny Budget",
            "email": "tiny@example.edu",
            "program_id": prog_id,
            "budget_usd": 0.0001,  # 100 micros
            "generate_initial_key": True,
        },
    )
    key = p_resp.json()["initial_plaintext_key"]

    # High max_tokens requires larger reservation -> rejected 402
    too_much = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": "demo-reasoner", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 512},
    )
    assert too_much.status_code == 402

    # Idempotent replay with sufficient budget
    p2 = client.post(
        "/api/admin/participants",
        headers={"X-CSRF-Token": admin_csrf},
        json={
            "name": "Idemp User",
            "email": "idemp@example.edu",
            "program_id": prog_id,
            "budget_usd": 5.0,
            "generate_initial_key": True,
        },
    )
    key2 = p2.json()["initial_plaintext_key"]
    headers = {"Authorization": f"Bearer {key2}", "Idempotency-Key": "idem-abc-123"}
    r1 = client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"model": "demo-chat", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64},
    )
    assert r1.status_code == 200
    bal1 = r1.json()["quotaforge"]["remaining_balance_micros"]

    r2 = client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"model": "demo-chat", "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64},
    )
    assert r2.status_code == 200
    assert r2.json()["quotaforge"]["remaining_balance_micros"] == bal1


def test_exact_decimal_pricing_and_version_stability(db_session) -> None:
    model = db_session.scalar(select(ModelCatalog).where(ModelCatalog.model_id == "demo-chat"))
    pv1 = db_session.scalar(
        select(ModelPricingVersion).where(ModelPricingVersion.model_id == "demo-chat", ModelPricingVersion.is_active == True)  # noqa: E712
    )
    assert model is not None and pv1 is not None
    usage = NormalizedUsage(input_tokens=1000, output_tokens=500, cached_tokens=200, reasoning_tokens=0)
    breakdown = calculate_actual_cost_micros(usage, pv1)
    assert breakdown is not None
    # Non-cached input = 800 * 500_000 / 1_000_000 = 400 micros
    # Output = 500 * 1_500_000 / 1_000_000 = 750 micros
    assert breakdown.input_cost_micros == 400
    assert breakdown.output_cost_micros == 750
    assert breakdown.total_cost_micros == 1150
    assert isinstance(Decimal(breakdown.total_cost_micros), Decimal)

    est = estimate_reservation_micros(
        estimated_input_tokens=1000, max_output_tokens=500, model=model, pricing=pv1
    )
    assert est >= 1150


def test_concurrent_reservations_prevent_overspend(test_db_session_factory) -> None:
    """Multiple concurrent reservations against a tight budget must never overspend."""
    with test_db_session_factory() as db:
        # Set participant #1 budget to exactly 1000 micros
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant", BudgetAccount.scope_id == 1
            )
        )
        assert acct is not None
        acct.allocated_micros = acct.consumed_micros + acct.reserved_micros + 1000
        db.commit()
        pv = db.scalar(select(ModelPricingVersion).limit(1))
        assert pv is not None
        pv_id = pv.id

    def try_reserve(idx: int) -> tuple[int, bool]:
        with test_db_session_factory() as db:
            try:
                reserve_budget_atomic(
                    db,
                    request_id=f"conc_req_{idx}",
                    idempotency_key=None,
                    organization_id=1,
                    program_id=1,
                    participant_id=1,
                    pricing_version_id=pv_id,
                    amount_micros=400,
                    model_id="demo-chat",
                )
                return idx, True
            except InsufficientBudgetError:
                return idx, False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(try_reserve, range(8)))

    # 1000 micros available, each reservation is 400 -> at most 2 can succeed!
    winning_ids = [f"conc_req_{idx}" for idx, ok in results if ok]
    assert len(winning_ids) == 2

    with test_db_session_factory() as db:
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant", BudgetAccount.scope_id == 1
            )
        )
        assert acct is not None
        assert acct.consumed_micros + acct.reserved_micros <= acct.allocated_micros
        # Idempotent double-settlement check on an actually successful reservation
        s1 = settle_reservation(db, request_id=winning_ids[0], actual_cost_micros=250, model_id="demo-chat")
        s2 = settle_reservation(db, request_id=winning_ids[0], actual_cost_micros=250, model_id="demo-chat")
        assert s1 is not None and s2 is not None
        assert s1.settled_micros == 250
        assert available_micros(acct) >= 0


def test_unresolved_accounting_admin_resolution(client: TestClient) -> None:
    admin_csrf = login_as_admin(client)
    unres = client.get("/api/admin/accounting/unresolved")
    assert unres.status_code == 200
    items = unres.json()["items"]
    assert len(items) >= 1
    req_id = items[0]["request_id"]

    res = client.post(
        f"/api/admin/accounting/unresolved/{req_id}/resolve",
        headers={"X-CSRF-Token": admin_csrf},
        json={"action": "settle", "settled_usd": 0.12, "note": "Verified upstream log"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "settled"


def test_gemini_provider_normalization_and_missing_usage(monkeypatch) -> None:
    """Verify Gemini adapter request mapping, usage extraction, and uncertain timeout handling."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-gemini-key")
    from app.core.config import get_settings

    get_settings.cache_clear()

    provider = GeminiProvider()
    req = NormalizedChatRequest(
        request_id="req_gem_1",
        model_id="gemini-2.5-flash",
        messages=[
            ChatMessage(role="system", content="Be concise."),
            ChatMessage(role="user", content="Hello Gemini"),
        ],
        max_tokens=128,
        temperature=0.4,
    )

    payload = provider._build_payload(req)
    assert payload["systemInstruction"]["parts"][0]["text"] == "Be concise."
    assert payload["contents"][0]["role"] == "user"
    assert payload["generationConfig"]["maxOutputTokens"] == 128

    # Mock httpx.AsyncClient.post for 200 with usageMetadata, 200 without usageMetadata, and Timeout
    class FakeResp:
        def __init__(self, status_code: int, data: dict):
            self.status_code = status_code
            self._data = data

        def json(self):
            return self._data

    async def run_cases():
        # Case 1: valid usageMetadata
        async def mock_post_ok(self, url, headers=None, json=None):
            return FakeResp(
                200,
                {
                    "responseId": "resp_1",
                    "candidates": [{"content": {"parts": [{"text": "Hi there!"}]}, "finishReason": "STOP"}],
                    "usageMetadata": {
                        "promptTokenCount": 12,
                        "candidatesTokenCount": 4,
                        "thoughtsTokenCount": 2,
                        "totalTokenCount": 18,
                    },
                },
            )

        monkeypatch.setattr(httpx.AsyncClient, "post", mock_post_ok)
        out1 = await provider.generate_chat_completion(req, api_key_override="test-fake-gemini-key")
        assert out1.is_simulated is False
        assert out1.content == "Hi there!"
        assert out1.usage.usage_metadata_available is True
        assert out1.usage.input_tokens == 12
        assert out1.usage.output_tokens == 4
        assert out1.usage.reasoning_tokens == 2

        # Case 2: missing usageMetadata -> must NOT fabricate usage
        async def mock_post_no_usage(self, url, headers=None, json=None):
            return FakeResp(
                200,
                {"candidates": [{"content": {"parts": [{"text": "Partial"}]}, "finishReason": "STOP"}]},
            )

        monkeypatch.setattr(httpx.AsyncClient, "post", mock_post_no_usage)
        out2 = await provider.generate_chat_completion(req, api_key_override="test-fake-gemini-key")
        assert out2.usage.usage_metadata_available is False
        assert out2.usage.input_tokens is None

        # Case 3: Timeout -> uncertain_outcome=True
        async def mock_post_timeout(self, url, headers=None, json=None):
            raise httpx.ReadTimeout("timed out")

        monkeypatch.setattr(httpx.AsyncClient, "post", mock_post_timeout)
        try:
            await provider.generate_chat_completion(req, api_key_override="test-fake-gemini-key")
            assert False, "Expected ProviderError on timeout"
        except ProviderError as exc:
            assert exc.uncertain_outcome is True
            assert exc.code == "provider_timeout"

    asyncio.run(run_cases())
    get_settings.cache_clear()


def test_simultaneous_settlements_and_release_race_consistency(test_db_session_factory) -> None:
    """Verify simultaneous settlements, duplicate settlement, and release-vs-settle race."""
    with test_db_session_factory() as db:
        pv = db.scalar(select(ModelPricingVersion).limit(1))
        assert pv is not None
        pv_id = pv.id
        acct_before = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant", BudgetAccount.scope_id == 1
            )
        )
        assert acct_before is not None
        initial_consumed = acct_before.consumed_micros
        initial_reserved = acct_before.reserved_micros

        for i in range(4):
            reserve_budget_atomic(
                db,
                request_id=f"sim_settle_{i}",
                idempotency_key=None,
                organization_id=1,
                program_id=1,
                participant_id=1,
                pricing_version_id=pv_id,
                amount_micros=500,
                model_id="demo-chat",
            )

    # 1. Simultaneous settlements across 4 distinct reservations
    def settle_one(idx: int) -> str:
        with test_db_session_factory() as db:
            res = settle_reservation(
                db, request_id=f"sim_settle_{idx}", actual_cost_micros=300, model_id="demo-chat"
            )
            return res.status if res else "none"

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(settle_one, [0, 1, 2]))
    assert statuses == ["settled", "settled", "settled"]

    # 2. Duplicate settlement attempts on already-settled reservation must be no-ops
    with ThreadPoolExecutor(max_workers=4) as pool:
        dup_statuses = list(pool.map(settle_one, [0, 0, 0, 0]))
    assert dup_statuses == ["settled", "settled", "settled", "settled"]

    # 3. Simultaneous release vs settlement race on sim_settle_3: only ONE wins
    def race_worker(action: str) -> str:
        with test_db_session_factory() as db:
            if action == "settle":
                res = settle_reservation(
                    db, request_id="sim_settle_3", actual_cost_micros=200, model_id="demo-chat"
                )
            else:
                res = release_reservation(
                    db, request_id="sim_settle_3", model_id="demo-chat", reason="race"
                )
            return res.status if res else "none"

    with ThreadPoolExecutor(max_workers=4) as pool:
        race_results = list(pool.map(race_worker, ["settle", "release", "settle", "release"]))
    assert len(set(race_results)) == 1
    expected_final_3 = 200 if race_results[0] == "settled" else 0

    with test_db_session_factory() as db:
        acct_after = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant", BudgetAccount.scope_id == 1
            )
        )
        assert acct_after is not None
        assert acct_after.reserved_micros == initial_reserved
        assert acct_after.consumed_micros == initial_consumed + 900 + expected_final_3

        # Ensure only 1 settlement ledger entry per participant for sim_settle_0
        entries = db.scalars(
            select(AccountingLedgerEntry).where(
                AccountingLedgerEntry.request_id == "sim_settle_0",
                AccountingLedgerEntry.scope_type == "participant",
                AccountingLedgerEntry.entry_type == "settlement",
            )
        ).all()
        assert len(entries) == 1


def test_daily_program_budget_enforcement_includes_pending_and_concurrent(
    test_db_session_factory,
) -> None:
    """Daily UTC program cap must account for settled + reserved + unresolved + incoming."""
    with test_db_session_factory() as db:
        pv = db.scalar(select(ModelPricingVersion).limit(1))
        assert pv is not None
        pv_id = pv.id

        # Reserve 400 and mark unresolved (still counts against daily cap)
        reserve_budget_atomic(
            db,
            request_id="daily_unres_1",
            idempotency_key=None,
            organization_id=1,
            program_id=1,
            participant_id=1,
            pricing_version_id=pv_id,
            amount_micros=400,
            model_id="demo-chat",
            program_max_daily_cost_micros=1000,
        )
        mark_reservation_unresolved(
            db, request_id="daily_unres_1", model_id="demo-chat", reason="timeout"
        )

    # Concurrent attempts of 350 micros each against remaining 600 daily cap -> only 1 can succeed
    def try_daily(idx: int) -> bool:
        with test_db_session_factory() as db:
            try:
                reserve_budget_atomic(
                    db,
                    request_id=f"daily_conc_{idx}",
                    idempotency_key=None,
                    organization_id=1,
                    program_id=1,
                    participant_id=1,
                    pricing_version_id=pv_id,
                    amount_micros=350,
                    model_id="demo-chat",
                    program_max_daily_cost_micros=1000,
                )
                return True
            except InsufficientBudgetError as exc:
                assert exc.scope == "program_daily"
                return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(try_daily, range(6)))

    assert sum(1 for r in results if r) == 1


def test_overage_above_reservation_recorded_explicitly(test_db_session_factory) -> None:
    """When actual usage exceeds reservation, full cost is consumed and overage is logged."""
    with test_db_session_factory() as db:
        pv = db.scalar(select(ModelPricingVersion).limit(1))
        assert pv is not None
        reserve_budget_atomic(
            db,
            request_id="overage_req_1",
            idempotency_key=None,
            organization_id=1,
            program_id=1,
            participant_id=1,
            pricing_version_id=pv.id,
            amount_micros=100,
            model_id="demo-chat",
        )
        res = settle_reservation(
            db, request_id="overage_req_1", actual_cost_micros=180, model_id="demo-chat"
        )
        assert res is not None
        assert res.settled_micros == 180
        entry = db.scalar(
            select(AccountingLedgerEntry).where(
                AccountingLedgerEntry.request_id == "overage_req_1",
                AccountingLedgerEntry.scope_type == "participant",
                AccountingLedgerEntry.entry_type == "settlement",
            )
        )
        assert entry is not None
        assert "OVERAGE: +80 micros" in entry.description
