from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import health, investigations, modules
from app.core.config import Settings
from app.core.logging import configure_logging
from app.modules.registry import build_default_registry
from app.orchestrator.router import InvestigationRouter
from app.storage.database import Database, InvestigationRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    app_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database = Database(app_settings.database_path)
        repository = InvestigationRepository(database)
        registry = build_default_registry()
        orchestrator = InvestigationRouter(app_settings, registry, repository)
        app.state.orchestrator = orchestrator
        app.state.registry = registry
        await orchestrator.seed_if_empty()
        yield

    app = FastAPI(title=app_settings.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix=app_settings.api_prefix)
    app.include_router(modules.router, prefix=app_settings.api_prefix)
    app.include_router(investigations.router, prefix=app_settings.api_prefix)
    return app


app = create_app()
