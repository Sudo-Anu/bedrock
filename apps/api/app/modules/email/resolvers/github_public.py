from __future__ import annotations

from typing import TYPE_CHECKING

from app.modules.base import ModuleInput
from app.modules.email.mappers.evidence_mapper import ResolverOutcome, map_github_commits
from app.modules.email.module import EmailResolverModule
from app.modules.email.normalizer import EmailAddress, cache_key
from app.modules.email.resolvers.http_client import fetch_provider, outcome_from_fetch

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext


class GitHubPublicModule(EmailResolverModule):
    name = "github_public"
    description = "Public GitHub commit/email association resolver (GitHub REST API)."
    cost = "medium"
    version = "1"

    def is_enabled(self, settings) -> bool:
        return bool(settings.email_module_enabled and settings.email_github_enabled)

    async def resolve(
        self,
        email: EmailAddress,
        request: ModuleInput,
        context: ExecutionContext,
    ) -> ResolverOutcome:
        settings = context.settings
        base = settings.email_github_api_base_url.rstrip("/")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Bedrock-OSINT/0.1",
        }
        if settings.github_token:
            headers["Authorization"] = f"Bearer {settings.github_token}"
        result = await fetch_provider(
            context,
            source="github_public",
            cache_key=cache_key(self.name, email.normalized, self.version, request.options),
            url=f"{base}/search/commits",
            params={"q": f"author-email:{email.normalized}", "per_page": "10"},
            headers=headers,
            expect="json",
            min_interval=float(settings.email_github_min_interval),
        )
        meta = {
            "retries": result.retries,
            "cache_hit": result.cache_hit,
            "http_status": result.http_status,
        }
        if result.status == "ok":
            if not isinstance(result.data, dict) or not isinstance(result.data.get("items"), list):
                return ResolverOutcome(status="failed", error_code="malformed_response", meta=meta)
            observations = map_github_commits(result.data["items"], email.normalized)
            return outcome_from_fetch(result, observations)
        return outcome_from_fetch(result, [])
