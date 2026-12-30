"""FastAPI application entrypoint for QuotaForge."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.api import (
    admin_analytics,
    admin_ops,
    admin_participants,
    admin_programs,
    auth,
    auth_self_service,
    gateway,
    health,
    invitations,
    onboarding,
    participant,
)
from app.core.config import get_settings
from app.database.seed import ensure_models_and_pricing, seed_demo_database
from app.database.session import SessionLocal, engine


def _verify_or_upgrade_schema() -> None:
    """Ensure database schema matches Alembic head instead of relying on create_all()."""
    settings = get_settings()
    backend_dir = Path(__file__).resolve().parent.parent
    alembic_ini = backend_dir / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    script = ScriptDirectory.from_config(alembic_cfg)
    head_rev = script.get_current_head()

    with engine.connect() as conn:
        inspector = inspect(conn)
        tables = set(inspector.get_table_names())
        ctx = MigrationContext.configure(conn)
        current_rev = ctx.get_current_revision()

    if current_rev == head_rev:
        return

    auto_migrate = os.getenv("AUTO_MIGRATE", "false" if settings.is_production else "true").lower() == "true"
    is_legacy_unstamped = current_rev is None and bool(tables - {"alembic_version"})

    if is_legacy_unstamped:
        raise RuntimeError(
            "Database schema is outdated or missing Alembic version metadata. "
            "Back up your database and run: cd backend && python -m alembic upgrade head"
        )
    if not auto_migrate:
        raise RuntimeError(
            f"Database migration required (current={current_rev}, head={head_rev}). "
            "Run: cd backend && python -m alembic upgrade head"
        )

    command.upgrade(alembic_cfg, "head")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_startup()
    if os.getenv("SKIP_STARTUP_INIT") != "1":
        _verify_or_upgrade_schema()
        with SessionLocal() as db:
            ensure_models_and_pricing(db)
            if settings.is_demo_mode:
                seed_demo_database(db, force_reset=False)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="QuotaForge API",
        version=settings.app_version,
        description="Open-source LLM API gateway and credit management platform.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key"],
    )

    app.include_router(health.router)
    app.include_router(gateway.router)
    app.include_router(auth.router)
    app.include_router(auth_self_service.router)
    app.include_router(onboarding.router)
    app.include_router(invitations.router)
    app.include_router(participant.router)
    app.include_router(admin_analytics.router)
    app.include_router(admin_programs.router)
    app.include_router(admin_participants.router)
    app.include_router(admin_ops.router)

    return app


app = create_app()
