from __future__ import annotations

import asyncio
from typing import Callable

from app.core.logging import get_logger
from app.modules.base import IntelligenceModule, ModuleInput, ModuleResult
from app.orchestrator.execution_context import ExecutionContext

logger = get_logger(__name__)


class ModuleRunner:
    """Runs modules independently under shared concurrency, timeout and cancellation."""

    def __init__(self, max_concurrency: int = 4, timeout_seconds: float = 15.0) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self.timeout_seconds = timeout_seconds

    async def run_all(
        self,
        modules: list[IntelligenceModule],
        request: ModuleInput,
        context: ExecutionContext,
        on_start: Callable[[str], None] | None = None,
        on_finish: Callable[[ModuleResult], None] | None = None,
    ) -> list[ModuleResult]:
        semaphore = self._semaphore

        async def run_one(module: IntelligenceModule) -> ModuleResult:
            if context.is_cancelled:
                result = ModuleResult(
                    module=module.name, status="skipped", summary="Investigation cancelled."
                )
                if on_finish:
                    on_finish(result)
                return result
            async with semaphore:
                if context.is_cancelled:
                    result = ModuleResult(
                        module=module.name, status="skipped", summary="Investigation cancelled."
                    )
                    if on_finish:
                        on_finish(result)
                    return result
                if on_start:
                    on_start(module.name)
                try:
                    result = await asyncio.wait_for(
                        module.run(request, context), timeout=self.timeout_seconds
                    )
                except asyncio.TimeoutError:
                    result = ModuleResult(
                        module=module.name,
                        status="timeout",
                        summary="Module timed out.",
                        error_code="timeout",
                    )
                except asyncio.CancelledError:
                    result = ModuleResult(
                        module=module.name, status="skipped", summary="Investigation cancelled."
                    )
                except Exception as exc:  # isolate failures per module
                    logger.exception("Module %s crashed", module.name)
                    result = ModuleResult(
                        module=module.name,
                        status="failed",
                        summary="Module execution failed.",
                        error_code=type(exc).__name__,
                    )
                if on_finish:
                    on_finish(result)
                return result

        tasks = [asyncio.create_task(run_one(module)) for module in modules]
        cancel_task = asyncio.create_task(context.wait_cancelled())
        done, pending = await asyncio.wait(
            [*tasks, cancel_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        if cancel_task in done and context.is_cancelled:
            for task in tasks:
                if not task.done():
                    task.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            normalized: list[ModuleResult] = []
            for module, res in zip(modules, results):
                if isinstance(res, ModuleResult):
                    normalized.append(res)
                else:
                    normalized.append(
                        ModuleResult(
                            module=module.name,
                            status="skipped",
                            summary="Investigation cancelled.",
                        )
                    )
            return normalized

        cancel_task.cancel()
        results = await asyncio.gather(*tasks)
        return list(results)
