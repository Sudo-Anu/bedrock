from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from app.modules.base import ModuleInput
from app.modules.email.mappers.evidence_mapper import map_gravatar, ResolverOutcome
from app.modules.email.module import EmailResolverModule
from app.modules.email.normalizer import EmailAddress, cache_key
from app.modules.email.resolvers.http_client import fetch_provider, outcome_from_fetch

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext


class GravatarModule(EmailResolverModule):
    name = "gravatar"
    description = "Public Gravatar profile resolver (public profile endpoint)."
    cost = "low"
    version = "1"

    def is_enabled(self, settings) -> bool:
        return bool(settings.email_module_enabled and settings.email_gravatar_enabled)

    async def resolve(
        self,
        email: EmailAddress,
        request: ModuleInput,
        context: ExecutionContext,
    ) -> ResolverOutcome:
        settings = context.settings
        # Gravatar's public profile endpoint is keyed by the MD5 of the lowercase address.
        digest = hashlib.md5(
            email.normalized.lower().encode("utf-8"), usedforsecurity=False
        ).hexdigest()
        base = settings.email_gravatar_base_url.rstrip("/")
        url = f"{base}/{digest}.json"
        result = await fetch_provider(
            context,
            source="gravatar",
            cache_key=cache_key(self.name, email.normalized, self.version, request.options),
            url=url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Bedrock-OSINT/0.1",
            },
            expect="json",
            min_interval=float(settings.email_gravatar_min_interval),
        )
        meta = {
            "retries": result.retries,
            "cache_hit": result.cache_hit,
            "http_status": result.http_status,
        }
        if result.status == "ok":
            if not isinstance(result.data, dict) or not isinstance(result.data.get("entry"), list):
                return ResolverOutcome(status="failed", error_code="malformed_response", meta=meta)
            observations = map_gravatar(result.data)
            return outcome_from_fetch(result, observations)
        return outcome_from_fetch(result, [])
