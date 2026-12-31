from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import health, investigations, modules
from app.core.config import Settings
from app.core.logging import configure_logging
from app.modules.registry import build_default_registry
from app.orchestrator.router import InvestigationRouter
from app.storage.database import Database, InvestigationRepository


def create_app(
    settings: Settings | None = None,
    http_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    configure_logging()
    app_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database = Database(app_settings.database_path)
        repository = InvestigationRepository(database)
        registry = build_default_registry(app_settings)
        http_client = httpx.AsyncClient(
            transport=http_transport,
            follow_redirects=True,
            timeout=app_settings.email_http_timeout_seconds + 2,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            headers={"User-Agent": "Bedrock-OSINT/0.1"},
        )
        orchestrator = InvestigationRouter(
            app_settings, registry, repository, http_client=http_client
        )
        app.state.orchestrator = orchestrator
        app.state.registry = registry
        try:
            await orchestrator.seed_if_empty()
            yield
        finally:
            await http_client.aclose()

    app = FastAPI(title=app_settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = app_settings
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
