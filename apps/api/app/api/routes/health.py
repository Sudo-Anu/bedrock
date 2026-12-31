from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import get_registry
from app.core.config import settings
from app.modules.registry import ModuleRegistry

router = APIRouter(tags=["health"])


@router.get("/health")
def health(
    request: Request,
    registry: ModuleRegistry = Depends(get_registry),
) -> dict:
    app_settings = getattr(request.app.state, "settings", settings)
    return {
        "status": "ok",
        "app": app_settings.app_name,
        "version": "0.1.0",
        "modules": len(registry.names()),
    }
