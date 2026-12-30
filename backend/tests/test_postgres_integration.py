"""PostgreSQL integration tests for concurrent reservations, settlements, and daily caps.

Runs when TEST_DATABASE_URL (pointing to an isolated PostgreSQL test database) is set.
Skips cleanly in local SQLite-only environments without PostgreSQL.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.accounting.ledger import (
    InsufficientBudgetError,
    available_micros,
    release_reservation,
    reserve_budget_atomic,
    settle_reservation,
)
from app.database.seed import seed_demo_database
from app.database.session import Base
from app.models import BudgetAccount, ModelPricingVersion

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.fixture()
def pg_session_factory():
    if not TEST_DATABASE_URL or not TEST_DATABASE_URL.startswith("postgresql"):
        pytest.skip("TEST_DATABASE_URL (PostgreSQL) not configured; skipping PostgreSQL integration test.")

    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, future=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionLocal() as db:
        seed_demo_database(db, force_reset=False)

    yield SessionLocal
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_postgres_concurrent_reservations_and_settlements(pg_session_factory) -> None:
    with pg_session_factory() as db:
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
        with pg_session_factory() as db:
            try:
                reserve_budget_atomic(
                    db,
                    request_id=f"pg_conc_{idx}",
                    idempotency_key=None,
                    organization_id=1,
                    program_id=1,
                    participant_id=1,
                    pricing_version_id=pv_id,
                    amount_micros=400,
                    model_id="demo-chat",
                    program_max_daily_cost_micros=1000,
                )
                return idx, True
            except InsufficientBudgetError:
                return idx, False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(try_reserve, range(8)))

    winning_ids = [f"pg_conc_{idx}" for idx, ok in results if ok]
    assert len(winning_ids) == 2
    target_req_id = winning_ids[0]

    # Simultaneous settlement + release race on an actually successful reservation: only ONE can win
    def race_settle_or_release(mode: str) -> str:
        with pg_session_factory() as db:
            if mode == "settle":
                res = settle_reservation(
                    db, request_id=target_req_id, actual_cost_micros=250, model_id="demo-chat"
                )
            else:
                res = release_reservation(
                    db, request_id=target_req_id, model_id="demo-chat", reason="race_test"
                )
            return res.status if res else "none"

    with ThreadPoolExecutor(max_workers=4) as pool:
        winners = list(pool.map(race_settle_or_release, ["settle", "release", "settle", "release"]))

    assert len(set(winners)) == 1
    assert winners[0] in ("settled", "released")

    with pg_session_factory() as db:
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == "participant", BudgetAccount.scope_id == 1
            )
        )
        assert acct is not None
        assert available_micros(acct) >= 0
