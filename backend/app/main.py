"""FastAPI application entrypoint for QuotaForge."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
from app.database.session import Base, SessionLocal, engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_startup()
    if os.getenv("SKIP_STARTUP_INIT") != "1":
        Base.metadata.create_all(bind=engine)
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
