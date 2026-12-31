from __future__ import annotations

from fastapi import Request

from app.orchestrator.router import InvestigationRouter
from app.modules.registry import ModuleRegistry


def get_orchestrator(request: Request) -> InvestigationRouter:
    return request.app.state.orchestrator


def get_registry(request: Request) -> ModuleRegistry:
    return request.app.state.registry
