"""Pytest fixtures for QuotaForge backend test suite."""

from __future__ import annotations

import asyncio
import os
import shutil
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Ensure fast deterministic tests
os.environ["OPERATING_MODE"] = "demo"
os.environ["APP_ENV"] = "demo"
os.environ["DEMO_PROVIDER_LATENCY_MS"] = "0"
os.environ["SKIP_STARTUP_INIT"] = "1"

from app.core.config import get_settings  # noqa: E402
from app.database.seed import seed_demo_database  # noqa: E402
from app.database.session import Base, _configure_sqlite_pragma, get_db  # noqa: E402
from app.gateway.rate_limiter import rate_limiter  # noqa: E402
from app.main import create_app  # noqa: E402


class SyncASGIClient:
    """Synchronous test client backed by httpx.ASGITransport (avoids anyio portal deadlocks)."""

    def __init__(self, app) -> None:
        self._loop = asyncio.new_event_loop()
        self._client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        return self._loop.run_until_complete(self._client.request(method, url, **kwargs))

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)

    def close(self) -> None:
        self._loop.run_until_complete(self._client.aclose())
        self._loop.close()


@pytest.fixture(scope="session")
def _base_seeded_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    base_dir = tmp_path_factory.mktemp("base_db")
    db_file = base_dir / "seeded_base.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
    event.listen(engine, "connect", _configure_sqlite_pragma)
    Base.metadata.create_all(bind=engine)
    BaseSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with BaseSession() as db:
        seed_demo_database(db, force_reset=False)
    engine.dispose()
    return db_file


@pytest.fixture()
def test_db_session_factory(_base_seeded_db: Path, tmp_path: Path):
    db_file = tmp_path / "test_quotaforge.db"
    shutil.copy2(_base_seeded_db, db_file)
    url = f"sqlite:///{db_file}"
    engine = create_engine(url, connect_args={"check_same_thread": False}, future=True)
    event.listen(engine, "connect", _configure_sqlite_pragma)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    yield TestingSessionLocal
    engine.dispose()


@pytest.fixture()
def db_session(test_db_session_factory) -> Generator[Session, None, None]:
    with test_db_session_factory() as db:
        yield db


@pytest.fixture()
def client(test_db_session_factory) -> Generator[SyncASGIClient, None, None]:
    rate_limiter.reset_memory()
    get_settings.cache_clear()
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        with test_db_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    c = SyncASGIClient(app)
    try:
        yield c
    finally:
        c.close()
        app.dependency_overrides.clear()
        rate_limiter.reset_memory()


def login_as_admin(client: SyncASGIClient) -> str:
    resp = client.post("/api/auth/demo-login", json={"role": "admin"})
    assert resp.status_code == 200
    return resp.json()["csrf_token"]


def login_as_participant(client: SyncASGIClient) -> str:
    resp = client.post("/api/auth/demo-login", json={"role": "participant"})
    assert resp.status_code == 200
    return resp.json()["csrf_token"]
