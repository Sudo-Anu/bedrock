from __future__ import annotations

import time
from typing import TYPE_CHECKING

from app.modules.base import ModuleInput, ModuleResult, utc_now
from app.modules.email.mappers.evidence_mapper import ResolverOutcome, to_evidence
from app.modules.email.normalizer import (
    EmailAddress,
    InvalidEmailError,
    normalize_email,
    redacted_email_ref,
)

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext


class EmailResolverModule:
    """Adapter from an email resolver to the shared platform IntelligenceModule contract."""

    name: str = "email_resolver"
    supported_input_types: set[str] = {"email"}
    description: str = "Email intelligence resolver"
    category: str = "email"
    cost: str = "medium"
    demo: bool = False
    version: str = "1"

    def is_enabled(self, settings) -> bool:
        """Whether the resolver is enabled by platform configuration."""
        return bool(settings.email_module_enabled)

    def is_configured(self, settings) -> bool:
        """Whether the resolver has everything it needs to query its provider."""
        return self.is_enabled(settings)

    def enabled(self, context: ExecutionContext) -> bool:
        return self.is_enabled(context.settings) and self.is_configured(context.settings)

    async def resolve(
        self,
        email: EmailAddress,
        request: ModuleInput,
        context: ExecutionContext,
    ) -> ResolverOutcome:
        raise NotImplementedError

    def _safe_log(
        self,
        context: ExecutionContext,
        *,
        email_ref: str,
        status: str,
        duration_ms: int,
        outcome: ResolverOutcome,
    ) -> None:
        http_status = outcome.meta.get("http_status")
        http_category = None
        if isinstance(http_status, int):
            http_category = f"{http_status // 100}xx"
        context.logger.info(
            "email resolver=%s email_ref=%s investigation_id=%s status=%s duration_ms=%s "
            "http_status_category=%s retries=%s cache_hit=%s",
            self.name,
            email_ref,
            context.investigation_id,
            status,
            duration_ms,
            http_category,
            outcome.meta.get("retries", 0),
            outcome.meta.get("cache_hit", False),
        )

    async def run(self, request: ModuleInput, context: ExecutionContext) -> ModuleResult:
        started = time.perf_counter()
        if context.is_cancelled:
            return ModuleResult(
                module=self.name,
                status="skipped",
                summary="Investigation cancelled.",
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        try:
            email = normalize_email(request.value)
        except InvalidEmailError:
            return ModuleResult(
                module=self.name,
                status="failed",
                summary="Email input failed module-level validation.",
                duration_ms=int((time.perf_counter() - started) * 1000),
                error_code="invalid_email",
            )

        email_ref = redacted_email_ref(email.normalized)
        if not self.enabled(context):
            outcome = ResolverOutcome(status="skipped", error_code="resolver_disabled")
        else:
            try:
                outcome = await self.resolve(email, request, context)
            except Exception as exc:  # isolate failures per resolver
                outcome = ResolverOutcome(status="failed", error_code=type(exc).__name__)

        if context.is_cancelled:
            outcome = ResolverOutcome(status="skipped", error_code="cancelled")

        evidence = to_evidence(outcome.observations, utc_now()) if outcome.status == "completed" else []
        if outcome.status not in {
            "completed",
            "no_results",
            "skipped",
            "rate_limited",
            "timeout",
            "unavailable",
            "failed",
        }:
            outcome = ResolverOutcome(
                status="failed", error_code=outcome.error_code or "invalid_status"
            )
            evidence = []

        if outcome.status == "completed":
            summary = f"{len(evidence)} evidence item(s) returned by {self.name}."
        elif outcome.status == "no_results":
            summary = "No public records found."
        elif outcome.status == "skipped":
            summary = (
                "Resolver skipped: disabled or not configured."
                if outcome.error_code in {"resolver_disabled", "provider_not_configured"}
                else "Resolver skipped."
            )
        elif outcome.status == "rate_limited":
            summary = "Provider rate limit reached."
        elif outcome.status == "timeout":
            summary = "Provider request timed out."
        elif outcome.status == "unavailable":
            summary = "Provider unavailable."
        else:
            summary = "Resolver failed to process provider response."

        duration_ms = int((time.perf_counter() - started) * 1000)
        self._safe_log(
            context,
            email_ref=email_ref,
            status=outcome.status,
            duration_ms=duration_ms,
            outcome=outcome,
        )
        return ModuleResult(
            module=self.name,
            status=outcome.status,
            evidence=evidence,
            summary=summary,
            duration_ms=duration_ms,
            error_code=outcome.error_code,
        )


def build_email_modules() -> list[EmailResolverModule]:
    from app.modules.email.providers.breach_metadata import BreachMetadataModule
    from app.modules.email.resolvers.github_public import GitHubPublicModule
    from app.modules.email.resolvers.gravatar import GravatarModule
    from app.modules.email.resolvers.pgp import PGPModule

    return [
        GravatarModule(),
        GitHubPublicModule(),
        PGPModule(),
        BreachMetadataModule(),
    ]


__all__ = ["EmailResolverModule", "build_email_modules"]
