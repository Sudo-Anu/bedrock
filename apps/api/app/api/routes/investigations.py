from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_orchestrator
from app.orchestrator.router import InvestigationRouter
from app.storage.models import CreateInvestigationRequest, RefreshRequest

router = APIRouter(prefix="/investigations", tags=["investigations"])


@router.post("", status_code=201)
async def create_investigation(
    payload: CreateInvestigationRequest,
    orchestrator: InvestigationRouter = Depends(get_orchestrator),
):
    try:
        return await orchestrator.create_investigation(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("")
def list_investigations(orchestrator: InvestigationRouter = Depends(get_orchestrator)):
    return {"items": orchestrator.list_investigations()}


@router.get("/{investigation_id}")
def get_investigation(
    investigation_id: str,
    orchestrator: InvestigationRouter = Depends(get_orchestrator),
):
    investigation = orchestrator.get_investigation(investigation_id)
    if not investigation:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return investigation


@router.get("/{investigation_id}/results")
def get_results(
    investigation_id: str,
    orchestrator: InvestigationRouter = Depends(get_orchestrator),
):
    report = orchestrator.get_results(investigation_id)
    if not report:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return report


@router.get("/{investigation_id}/events")
def get_events(
    investigation_id: str,
    after_id: int = Query(default=0, ge=0),
    orchestrator: InvestigationRouter = Depends(get_orchestrator),
):
    events = orchestrator.get_events(investigation_id, after_id)
    if events is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return {"items": events}


@router.post("/{investigation_id}/cancel")
def cancel_investigation(
    investigation_id: str,
    orchestrator: InvestigationRouter = Depends(get_orchestrator),
):
    investigation = orchestrator.cancel(investigation_id)
    if not investigation:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return investigation


@router.post("/{investigation_id}/refresh")
async def refresh_investigation(
    investigation_id: str,
    payload: RefreshRequest | None = None,
    orchestrator: InvestigationRouter = Depends(get_orchestrator),
):
    try:
        investigation = await orchestrator.refresh(
            investigation_id, payload.modules if payload else None
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not investigation:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return investigation
