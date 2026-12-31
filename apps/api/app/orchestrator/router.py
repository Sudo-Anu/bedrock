from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import validate_input
from app.modules.base import ModuleInput, ModuleResult
from app.modules.registry import ModuleRegistry
from app.orchestrator.execution_context import ExecutionContext
from app.orchestrator.planner import Planner
from app.orchestrator.runner import ModuleRunner
from app.reporting.json_export import build_report
from app.services.aggregation import aggregate_results
from app.storage.database import InvestigationRepository
from app.storage.models import CreateInvestigationRequest

logger = get_logger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class InvestigationRouter:
    """Central orchestrator: validates requests, plans modules, runs and aggregates."""

    def __init__(
        self,
        settings: Settings,
        registry: ModuleRegistry,
        repository: InvestigationRepository,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.repository = repository
        self.planner = Planner()
        self.runner = ModuleRunner(
            max_concurrency=settings.max_concurrent_modules,
            timeout_seconds=settings.module_timeout_seconds,
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_investigations)
        self._contexts: dict[str, ExecutionContext] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    async def create_investigation(self, request: CreateInvestigationRequest) -> dict:
        valid, error = validate_input(request.input_type, request.value)
        if not valid:
            raise ValueError(error or "Invalid input.")
        modules = self._plan(
            request.input_type, request.mode, request.modules
        )
        investigation_id = uuid.uuid4().hex
        now = _now()
        record = self.repository.create(
            {
                "id": investigation_id,
                "input_type": request.input_type,
                "value": request.value,
                "mode": request.mode,
                "status": "pending",
                "requested_modules": request.modules,
                "selected_modules": [m.name for m in modules],
                "created_at": now,
            }
        )
        for module in modules:
            self.repository.create_run(investigation_id, module.name, "pending")
        self.repository.add_event(
            investigation_id,
            "created",
            f"Investigation created for {request.input_type} input.",
            {"modules": [m.name for m in modules], "mode": request.mode},
            now,
        )
        self._contexts[investigation_id] = ExecutionContext(investigation_id, self.settings)
        task = asyncio.create_task(
            self._execute(investigation_id, request, modules)
        )
        self._tasks[investigation_id] = task
        return record

    def _plan(self, input_type: str, mode: str, requested: list[str]):
        try:
            return self.planner.plan(self.registry, input_type, mode, requested)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    async def _execute(self, investigation_id: str, request: CreateInvestigationRequest, modules) -> None:
        context = self._contexts[investigation_id]
        try:
            async with self._semaphore:
                if context.is_cancelled:
                    self._mark_cancelled(investigation_id)
                    return
                started_at = _now()
                self.repository.update(
                    investigation_id, status="running", started_at=started_at
                )
                self.repository.add_event(
                    investigation_id,
                    "started",
                    f"Execution started with {len(modules)} module(s).",
                    {"modules": [m.name for m in modules]},
                    started_at,
                )

                def on_start(name: str) -> None:
                    ts = _now()
                    self.repository.update_run_started(investigation_id, name, ts)
                    self.repository.add_event(
                        investigation_id, "module_started", f"Module {name} started.", {"module": name}, ts
                    )

                def on_finish(result: ModuleResult) -> None:
                    ts = _now()
                    self.repository.update_run(
                        investigation_id,
                        result.module,
                        status=result.status,
                        summary=result.summary,
                        error_code=result.error_code,
                        duration_ms=result.duration_ms,
                        completed_at=ts,
                    )
                    self.repository.add_event(
                        investigation_id,
                        "module_finished",
                        f"Module {result.module} finished: {result.status}.",
                        {"module": result.module, "status": result.status},
                        ts,
                    )

                module_input = ModuleInput(
                    investigation_id=investigation_id,
                    input_type=request.input_type,
                    value=request.value,
                    options=request.options,
                )
                results = await self.runner.run_all(
                    modules, module_input, context, on_start=on_start, on_finish=on_finish
                )

                if context.is_cancelled:
                    self._mark_cancelled(investigation_id)
                    return

                aggregated = aggregate_results(
                    investigation_id, request.input_type, request.value, results
                )
                statuses = [r.status for r in results]
                module_count = len(statuses)
                failed_statuses = {"failed", "timeout", "unavailable", "rate_limited"}
                failed = sum(1 for s in statuses if s in failed_statuses)
                if module_count and failed == module_count:
                    final_status = "failed"
                elif failed > 0 or "skipped" in statuses:
                    final_status = "partial"
                else:
                    final_status = "completed"
                completed_at = _now()
                self.repository.update(
                    investigation_id,
                    status=final_status,
                    results=aggregated,
                    summary=aggregated["summary"],
                    completed_at=completed_at,
                )
                self.repository.add_event(
                    investigation_id,
                    "completed",
                    f"Investigation finished with status {final_status}.",
                    aggregated["summary"],
                    completed_at,
                )
        except asyncio.CancelledError:
            self._mark_cancelled(investigation_id)
            raise
        except Exception as exc:  # keep orchestrator robust
            logger.exception("Investigation %s failed", investigation_id)
            ts = _now()
            self.repository.update(
                investigation_id, status="failed", error=str(exc), completed_at=ts
            )
            self.repository.add_event(
                investigation_id, "failed", "Investigation failed unexpectedly.", {"error": str(exc)}, ts
            )

    def _mark_cancelled(self, investigation_id: str) -> None:
        ts = _now()
        existing = self.repository.get(investigation_id)
        if existing and existing["status"] in {"completed", "partial", "failed", "cancelled"}:
            return
        self.repository.update(
            investigation_id, status="cancelled", completed_at=ts, error="Cancelled by user."
        )
        self.repository.add_event(investigation_id, "cancelled", "Investigation cancelled.", {}, ts)

    async def wait_for(self, investigation_id: str) -> None:
        task = self._tasks.get(investigation_id)
        if task:
            try:
                await task
            except asyncio.CancelledError:
                pass

    def list_investigations(self) -> list[dict]:
        return self.repository.list()

    def get_investigation(self, investigation_id: str) -> dict | None:
        investigation = self.repository.get(investigation_id)
        if not investigation:
            return None
        investigation["module_runs"] = self.repository.list_runs(investigation_id)
        return investigation

    def get_results(self, investigation_id: str) -> dict | None:
        investigation = self.repository.get(investigation_id)
        if not investigation:
            return None
        runs = self.repository.list_runs(investigation_id)
        events = self.repository.list_events(investigation_id)
        return build_report(investigation, runs, events)

    def get_events(self, investigation_id: str, after_id: int = 0) -> list[dict] | None:
        investigation = self.repository.get(investigation_id)
        if not investigation:
            return None
        events = self.repository.list_events(investigation_id)
        return [e for e in events if e["id"] > after_id]

    def cancel(self, investigation_id: str) -> dict | None:
        investigation = self.repository.get(investigation_id)
        if not investigation:
            return None
        context = self._contexts.get(investigation_id)
        if investigation["status"] in {"completed", "partial", "failed", "cancelled"}:
            return self.get_investigation(investigation_id)
        if context:
            context.cancel()
        ts = _now()
        self.repository.add_event(
            investigation_id, "cancel_requested", "Cancellation requested.", {}, ts
        )
        task = self._tasks.get(investigation_id)
        if task and task.done():
            self._mark_cancelled(investigation_id)
        return self.get_investigation(investigation_id)

    async def refresh(self, investigation_id: str, requested_modules: list[str] | None = None) -> dict | None:
        investigation = self.repository.get(investigation_id)
        if not investigation:
            return None
        if investigation["status"] in {"pending", "running"}:
            raise ValueError("Investigation is still running.")
        requested = requested_modules or investigation.get("selected_modules") or []
        modules = self._plan(investigation["input_type"], investigation["mode"], requested)
        self.repository.delete_runs(investigation_id)
        for module in modules:
            self.repository.create_run(investigation_id, module.name, "pending")
        ts = _now()
        self.repository.update(
            investigation_id,
            status="pending",
            selected_modules=[m.name for m in modules],
            results=None,
            summary=None,
            error=None,
            started_at=None,
            completed_at=None,
        )
        self.repository.add_event(
            investigation_id,
            "refresh_requested",
            f"Refresh requested for {len(modules)} module(s).",
            {"modules": [m.name for m in modules]},
            ts,
        )
        request = CreateInvestigationRequest(
            input_type=investigation["input_type"],
            value=investigation["value"],
            mode=investigation["mode"],
            modules=[m.name for m in modules],
        )
        self._contexts[investigation_id] = ExecutionContext(investigation_id, self.settings)
        self._tasks[investigation_id] = asyncio.create_task(
            self._execute(investigation_id, request, modules)
        )
        return self.get_investigation(investigation_id)

    async def seed_if_empty(self) -> None:
        if not self.settings.seed_demo_data or self.repository.count() > 0:
            return
        samples = [
            CreateInvestigationRequest(
                input_type="email", value="analyst@example.com", mode="standard"
            ),
            CreateInvestigationRequest(
                input_type="domain", value="example.com", mode="quick"
            ),
            CreateInvestigationRequest(
                input_type="username", value="ghost_analyst", mode="standard"
            ),
            CreateInvestigationRequest(
                input_type="phone", value="+14155550123", mode="standard"
            ),
        ]
        for sample in samples:
            record = await self.create_investigation(sample)
            await self.wait_for(record["id"])
