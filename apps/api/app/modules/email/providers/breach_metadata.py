from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.modules.base import ModuleInput
from app.modules.email.mappers.evidence_mapper import ResolverOutcome, map_breach_metadata
from app.modules.email.module import EmailResolverModule
from app.modules.email.normalizer import EmailAddress, cache_key
from app.modules.email.resolvers.http_client import fetch_provider, outcome_from_fetch

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext


@dataclass
class BreachProviderConfig:
    enabled: bool
    api_key: str
    url: str

    @property
    def configured(self) -> bool:
        return bool(self.enabled and self.api_key and self.url)

    @classmethod
    def from_context(cls, context: ExecutionContext) -> "BreachProviderConfig":
        settings = context.settings
        return cls(
            enabled=bool(settings.email_breach_metadata_enabled),
            api_key=settings.breach_provider_api_key,
            url=settings.breach_provider_url,
        )


class BreachMetadataModule(EmailResolverModule):
    name = "breach_metadata"
    description = "Optional authorized breach-exposure metadata adapter (disabled unless configured)."
    cost = "medium"
    version = "1"

    def is_enabled(self, settings) -> bool:
        return bool(settings.email_module_enabled)

    def is_configured(self, settings) -> bool:
        return bool(
            settings.email_module_enabled
            and settings.email_breach_metadata_enabled
            and settings.breach_provider_api_key
            and settings.breach_provider_url
        )

    def enabled(self, context: ExecutionContext) -> bool:
        # Keep the adapter eligible so an unconfigured optional provider reports
        # a clear `skipped` result instead of making the investigation fail.
        return self.is_enabled(context.settings)

    async def resolve(
        self,
        email: EmailAddress,
        request: ModuleInput,
        context: ExecutionContext,
    ) -> ResolverOutcome:
        config = BreachProviderConfig.from_context(context)
        if not config.configured:
            return ResolverOutcome(status="skipped", error_code="provider_not_configured")

        provider_name = "configured_breach_provider"
        result = await fetch_provider(
            context,
            source="breach_metadata",
            cache_key=cache_key(self.name, email.normalized, self.version, request.options),
            url=config.url,
            params={"email": email.normalized},
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {config.api_key}",
                "User-Agent": "Bedrock-OSINT/0.1",
            },
            expect="json",
            min_interval=float(context.settings.email_breach_min_interval),
        )
        if result.status == "ok":
            if not isinstance(result.data, dict):
                return ResolverOutcome(
                    status="failed",
                    error_code="malformed_response",
                    meta={
                        "retries": result.retries,
                        "cache_hit": result.cache_hit,
                        "http_status": result.http_status,
                    },
                )
            observations = map_breach_metadata(result.data, provider_name)
            return outcome_from_fetch(result, observations)
        return outcome_from_fetch(result, [])


__all__ = ["BreachMetadataModule", "BreachProviderConfig"]
