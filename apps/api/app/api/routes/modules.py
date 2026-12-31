from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_registry
from app.modules.registry import ModuleRegistry

router = APIRouter(tags=["modules"])


@router.get("/modules")
def list_modules(registry: ModuleRegistry = Depends(get_registry)) -> dict:
    return {"items": registry.list_metadata()}
