from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any, Callable

from app.modules.base import Evidence, IntelligenceModule, ModuleInput, ModuleResult, utc_now
from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext

logger = get_logger(__name__)


def evidence(
    *,
    value: str,
    evidence_type: str,
    source: str,
    source_url: str | None,
    confidence: float,
    verification_status: str = "single_source",
    metadata: dict[str, Any] | None = None,
) -> Evidence:
    return Evidence(
        value=value,
        evidence_type=evidence_type,
        source=source,
        source_url=source_url,
        observed_at=utc_now(),
        confidence=confidence,
        verification_status=verification_status,
        metadata={"demo": True, **(metadata or {})},
    )


class DemoModule:
    """Base class for demo intelligence modules.

    Each module returns deterministic, clearly-labelled demo evidence through the
    shared module contract so the orchestrator and UI can be exercised without
    external integrations.
    """

    name: str = "demo"
    supported_input_types: set[str] = set()
    description: str = "Demo module"
    category: str = "demo"
    cost: str = "low"
    demo: bool = True
    delay_seconds: float = 0.12

    async def _collect(self, request: ModuleInput) -> tuple[list[Evidence], str]:
        return [], "Demo module completed with no sample evidence."

    async def run(self, request: ModuleInput, context: "ExecutionContext") -> ModuleResult:
        started = time.perf_counter()
        # Cooperative cancellation + small delay so module states are observable in the UI.
        for _ in range(int(self.delay_seconds / 0.03)):
            if context.is_cancelled:
                return ModuleResult(
                    module=self.name,
                    status="skipped",
                    summary="Cancelled before completion.",
                    duration_ms=int((time.perf_counter() - started) * 1000),
                )
            await asyncio.sleep(0.03)
        try:
            items, summary = await self._collect(request)
            duration_ms = int((time.perf_counter() - started) * 1000)
            status = "completed" if items else "no_results"
            return ModuleResult(
                module=self.name,
                status=status,
                evidence=items,
                summary=summary,
                duration_ms=duration_ms,
            )
        except Exception as exc:  # modules must not break unrelated work
            logger.exception("demo module %s failed", self.name)
            return ModuleResult(
                module=self.name,
                status="failed",
                summary="Module execution failed.",
                duration_ms=int((time.perf_counter() - started) * 1000),
                error_code=type(exc).__name__,
            )
