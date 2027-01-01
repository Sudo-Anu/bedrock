from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from app.core.logging import get_logger
from app.modules.base import Evidence, ModuleInput, ModuleResult
from app.modules.username.anchors import AnchorManager
from app.modules.username.attribution import (
    AttributionEngine,
    DEFAULT_SIGNAL_WEIGHTS,
    MODEL_VERSION as ATTRIBUTION_MODEL_VERSION,
)
from app.modules.username.config import IdentityDiscoveryConfig
from app.modules.username.entropy import (
    MODEL_VERSION as UNIQUENESS_MODEL_VERSION,
    analyze_handle,
    uniqueness_band,
)
from app.modules.username.extraction import (
    build_cross_candidate_signals,
    build_profile_evidence,
    build_search_snippet_evidence,
)
from app.modules.username.input_classifier import (
    classify_identifier,
    seed_specs_from_options,
)
from app.modules.username.net import canonicalize_url, url_host, validate_public_url
from app.modules.username.normalization import InvalidIdentityInput, normalize_identifier
from app.modules.username.pivots import BoundedPivotManager
from app.modules.username.platforms import (
    PlatformAdapter,
    ProfileObservation,
    build_default_platform_registry,
)
from app.modules.username.platforms.base import bounded_excerpt, normalize_profile_links
from app.modules.username.query_planner import (
    TEMPLATE_VERSION,
    QueryPlanner,
    QueryPlanResult,
)
from app.modules.username.schemas import (
    EvidenceObservation,
    ExistenceState,
    HandleUniqueness,
    IdentityAnchor,
    IdentityCandidate,
    IdentitySeed,
    PivotCandidate,
    ProviderStatusRecord,
    SearchHitRecord,
    SearchQuery,
)
from app.modules.username.search_providers import (
    SearchResponse,
    build_default_search_providers,
)
from app.modules.username.variants import (
    VariantRecord,
    generate_handle_variants,
    generate_name_variants,
)
from app.modules.username.verification import existence_confidence

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext

logger = get_logger(__name__)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@dataclass
class _CandidateState:
    candidate: IdentityCandidate
    base_evidence: list[EvidenceObservation] = field(default_factory=list)
    observation: ProfileObservation | None = None
    observation_by_source: dict[str, ProfileObservation] = field(default_factory=dict)
    hit_provenance: list[SearchHitRecord] = field(default_factory=list)


@dataclass
class _ProviderRuntime:
    record: ProviderStatusRecord
    last_status: str = "configured"


class IdentityDiscoveryModule:
    """Unified nickname/name identity discovery module (nickname.md)."""

    name = "identity_discovery"
    supported_input_types = {"username", "nickname", "name", "identity"}
    category = "username"
    description = (
        "Unified nickname, username and name discovery with anchors, bounded variants, "
        "public profile verification, attribution scoring and bounded pivots."
    )
    cost = "low"
    demo = False

    def is_enabled(self, settings: Any) -> bool:
        return bool(getattr(settings, "identity_discovery_enabled", True))

    def is_configured(self, settings: Any) -> bool:
        return True

    async def run(self, request: ModuleInput, context: "ExecutionContext") -> ModuleResult:
        started = time.perf_counter()
        if context.is_cancelled:
            return ModuleResult(
                module=self.name,
                status="skipped",
                summary="Identity discovery cancelled before start.",
                error_code="cancelled",
                duration_ms=0,
            )
        try:
            result = await _IdentityRun(self, request, context, started).execute()
            result.duration_ms = int((time.perf_counter() - started) * 1000)
            return result
        except InvalidIdentityInput as exc:
            return ModuleResult(
                module=self.name,
                status="failed",
                summary=f"Invalid identity input: {exc}",
                error_code="invalid_identity_input",
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        except asyncio.CancelledError:
            return ModuleResult(
                module=self.name,
                status="skipped",
                summary="Identity discovery cancelled.",
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        except Exception as exc:  # isolate module failure
            logger.exception("identity_discovery failed")
            return ModuleResult(
                module=self.name,
                status="failed",
                summary="Identity discovery failed unexpectedly.",
                error_code=type(exc).__name__,
                duration_ms=int((time.perf_counter() - started) * 1000),
            )


class _IdentityRun:
    def __init__(
        self,
        module: IdentityDiscoveryModule,
        request: ModuleInput,
        context: "ExecutionContext",
        started: float,
    ) -> None:
        self.module = module
        self.request = request
        self.context = context
        self.started = started
        self.options: dict[str, Any] = dict(request.options or {})
        self.config = IdentityDiscoveryConfig.from_settings(context.settings)
        timeout = float(getattr(context.settings, "module_timeout_seconds", 15.0) or 15.0)
        self.deadline = started + max(1.0, timeout - 0.75)

        self.seeds: list[IdentitySeed] = []
        self.seed_by_id: dict[str, IdentitySeed] = {}
        self.anchors = AnchorManager()
        self.variants_by_seed: dict[str, list[VariantRecord]] = {}
        self.seed_uniqueness: dict[str, HandleUniqueness] = {}

        self.candidate_states: dict[str, _CandidateState] = {}
        self.candidate_key_index: dict[str, str] = {}
        self.resolved_url_observations: dict[str, ProfileObservation] = {}

        self.queries: list[SearchQuery] = []
        self.query_by_id: dict[str, SearchQuery] = {}
        self.query_variant_map: dict[str, VariantRecord] = {}
        self.query_pivot_map: dict[str, PivotCandidate] = {}
        self.query_remaining = self.config.max_queries_per_investigation
        self.search_hits: list[SearchHitRecord] = []
        self.provider_fetches = 0

        self.search_registry = build_default_search_providers(context.settings)
        self.platform_registry = build_default_platform_registry(context.settings)
        self.provider_runtime: dict[tuple[str, str], _ProviderRuntime] = {}
        self.search_enabled = self.config.search_engine_enabled and bool(
            self.options.get("enable_search_engine_queries", True)
        )
        self.platform_enabled = self.config.platform_lookup_enabled and bool(
            self.options.get("enable_platform_lookup", True)
        )
        self.configured_search = []
        self.configured_platforms: list[PlatformAdapter] = []
        self.enabled_platforms: list[PlatformAdapter] = []

        self.warnings: list[str] = []
        self.stage_states: list[dict[str, Any]] = []
        self.partial = False
        self.pivot_manager: BoundedPivotManager | None = None
        self.processed_pivot_count = 0
        self.admitted_candidates: set[str] = set()
        self.pivot_rejections: list[dict[str, Any]] = []
        self.final_cross_evidence: dict[str, list[EvidenceObservation]] = {}
        self._query_planner = QueryPlanner()
        self._attribution = AttributionEngine()
        self._candidate_counter = 0
        self._seed_variants_for_pivot: dict[str, list[VariantRecord]] = {}
        self._final_evidence: list[Evidence] = []
        self.unanchored_real_name = False

    # ------------------------------------------------------------------ utils
    def _stage(self, name: str, status: str, reason: str | None = None, **extra: Any) -> None:
        item: dict[str, Any] = {"stage": name, "status": status}
        if reason:
            item["reason"] = reason
        item.update(extra)
        self.stage_states.append(item)

    def _warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def _expired(self) -> bool:
        return time.monotonic() >= self.deadline

    def _cancelled(self) -> bool:
        return self.context.is_cancelled

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _provider(self, kind: str, name: str) -> _ProviderRuntime:
        key = (kind, name)
        runtime = self.provider_runtime.get(key)
        if runtime is None:
            runtime = _ProviderRuntime(
                record=ProviderStatusRecord(kind=kind, name=name, status="configured")  # type: ignore[arg-type]
            )
            self.provider_runtime[key] = runtime
        return runtime

    def _mark_provider_success(
        self,
        kind: str,
        name: str,
        *,
        status: str = "ok",
        http_status: int | None = None,
        cache_hit: bool = False,
        retries: int = 0,
        message: str | None = None,
    ) -> None:
        runtime = self._provider(kind, name)
        rec = runtime.record
        rec.calls += 1
        rec.successes += 1
        if cache_hit:
            rec.cache_hit = True
            rec.cache_hits += 1
        if http_status is not None:
            rec.http_status = http_status
        rec.retries = max(rec.retries, retries)
        rec.status = "ok"
        if message:
            rec.message = message
        runtime.last_status = status

    def _mark_provider_failure(
        self,
        kind: str,
        name: str,
        *,
        status: str,
        http_status: int | None = None,
        cache_hit: bool = False,
        retries: int = 0,
        message: str | None = None,
    ) -> None:
        runtime = self._provider(kind, name)
        rec = runtime.record
        rec.calls += 1
        rec.failures += 1
        if cache_hit:
            rec.cache_hit = True
            rec.cache_hits += 1
        if http_status is not None:
            rec.http_status = http_status
        rec.retries = max(rec.retries, retries)
        rec.status = status
        if message:
            rec.message = message
        runtime.last_status = status

    def _mark_provider_not_found(
        self,
        kind: str,
        name: str,
        *,
        http_status: int | None = None,
        cache_hit: bool = False,
        retries: int = 0,
        message: str | None = None,
    ) -> None:
        runtime = self._provider(kind, name)
        rec = runtime.record
        rec.calls += 1
        rec.successes += 1
        if cache_hit:
            rec.cache_hit = True
            rec.cache_hits += 1
        if http_status is not None:
            rec.http_status = http_status
        rec.retries = max(rec.retries, retries)
        if rec.failures == 0:
            rec.status = "ok"
        if message:
            rec.message = message
        runtime.last_status = "not_found"

    # ------------------------------------------------------------------ setup
    def _prepare_seeds_and_anchors(self) -> None:
        raw_specs = seed_specs_from_options(
            self.request.value, self.request.input_type, self.options
        )
        for index, spec in enumerate(raw_specs, start=1):
            hint = spec.get("hint_type")
            value = str(spec["value"])
            identifier_type = classify_identifier(value, hint_type=hint)
            try:
                normalized = normalize_identifier(
                    value,
                    identifier_type,
                    max_handle_length=self.config.max_handle_length,
                    max_name_length=self.config.max_name_length,
                )
            except InvalidIdentityInput as exc:
                if index == 1:
                    raise
                self._warn(f"Skipped invalid additional identifier '{value[:32]}': {exc}")
                continue
            seed = IdentitySeed(
                seed_id=f"seed_{index}",
                original_value=normalized.original,
                normalized_value=normalized.normalized,
                comparison_value=normalized.comparison,
                identifier_type=identifier_type,
            )
            self.seeds.append(seed)
            self.seed_by_id[seed.seed_id] = seed
        if not self.seeds:
            raise InvalidIdentityInput("No valid identity seed was supplied.")
        self._stage(
            "normalize_seeds",
            "completed",
            seed_count=len(self.seeds),
        )

        anchors_option = self.options.get("anchors")
        if isinstance(anchors_option, dict):
            self.anchors.add_options(
                anchors_option,
                max_handle_length=self.config.max_handle_length,
                max_name_length=self.config.max_name_length,
            )
        # Additional identifiers act as anchors when a primary value is present.
        for seed in self.seeds[1:]:
            if seed.identifier_type == "real_name":
                self.anchors.add(
                    "real_name",
                    seed.original_value,
                    max_handle_length=self.config.max_handle_length,
                    max_name_length=self.config.max_name_length,
                )
            elif seed.identifier_type == "handle":
                self.anchors.add(
                    "known_handle",
                    seed.original_value,
                    max_handle_length=self.config.max_handle_length,
                    max_name_length=self.config.max_name_length,
                )
            elif seed.identifier_type == "domain":
                self.anchors.add(
                    "domain",
                    seed.original_value,
                    max_handle_length=self.config.max_handle_length,
                    max_name_length=self.config.max_name_length,
                )
            elif seed.identifier_type == "organization":
                self.anchors.add(
                    "organization",
                    seed.original_value,
                    max_handle_length=self.config.max_handle_length,
                    max_name_length=self.config.max_name_length,
                )
        self._stage("register_anchors", "completed", anchor_count=len(self.anchors.all()))
        self.unanchored_real_name = any(
            seed.identifier_type == "real_name" for seed in self.seeds
        ) and not self.anchors.has_useful_anchor()
        if self.unanchored_real_name:
            self._warn(
                "Unanchored real-name input ran as a narrow exact-name pass; results are high ambiguity and broad permutations were not generated."
            )

        for seed in self.seeds:
            if seed.identifier_type == "handle":
                uniqueness = analyze_handle(seed.normalized_value)
                self.seed_uniqueness[seed.seed_id] = uniqueness
        self._stage(
            "initial_uniqueness",
            "completed",
            handle_seed_count=len(self.seed_uniqueness),
        )

    def _prepare_providers(self) -> None:
        for provider in self.search_registry.all():
            runtime = self._provider("search_provider", provider.name)
            if not self.search_enabled:
                runtime.record.status = "disabled"
                runtime.last_status = "disabled"
            elif provider.is_configured(self.context.settings):
                runtime.record.status = "configured"
            else:
                runtime.record.status = "unconfigured"
                runtime.last_status = "unconfigured"
                runtime.record.message = "Provider credentials are not configured."
        if self.search_enabled:
            self.configured_search = self.search_registry.configured(self.context.settings)
            if not self.configured_search:
                self._warn("No search provider is configured; search queries were skipped.")
        else:
            self.configured_search = []

        configured_names = set(
            getattr(
                self.context.settings,
                "identity_enabled_platforms",
                list(self.config.enabled_platforms),
            )
            or []
        )
        for adapter in self.platform_registry.all():
            if adapter.name not in configured_names:
                continue
            self.enabled_platforms.append(adapter)
            runtime = self._provider("platform_adapter", adapter.name)
            if not self.platform_enabled:
                runtime.record.status = "disabled"
                runtime.last_status = "disabled"
            elif adapter.is_configured(self.context.settings):
                runtime.record.status = "configured"
                self.configured_platforms.append(adapter)
            else:
                runtime.record.status = "unconfigured"
                runtime.last_status = "unconfigured"
                runtime.record.message = "Platform adapter credentials are not configured."
        if not self.platform_enabled:
            self._warn("Platform profile lookup is disabled by request options.")
        self._stage(
            "provider_configuration",
            "completed",
            search_providers=len(self.configured_search),
            platform_adapters=len(self.configured_platforms),
        )

    # --------------------------------------------------------------- searches
    def _plan_exact_queries(self) -> None:
        if self.query_remaining <= 0:
            self._stage("plan_exact_queries", "skipped", "query_budget_exhausted")
            return
        provider_names = [provider.name for provider in self.configured_search]
        platforms = [adapter.name for adapter in self.configured_platforms]
        planned_count = 0
        for seed in self.seeds:
            if self.query_remaining <= 0:
                break
            plan = self._query_planner.plan_exact(
                seed=seed,
                candidate_id=seed.seed_id,
                anchors=self.anchors.sorted_strong_first(),
                platforms=platforms,
                provider_names=provider_names,
                budget=self.query_remaining,
                enabled_only_platforms=True,
            )
            for query in plan.queries:
                query.provider = provider_names[0] if len(provider_names) == 1 else (
                    ",".join(provider_names) if provider_names else None
                )
                self.queries.append(query)
                self.query_by_id[query.query_id] = query
                planned_count += 1
            self.query_remaining -= len(plan.queries)
        self._stage(
            "plan_exact_queries",
            "completed" if planned_count else "skipped",
            reason=None if planned_count else "no_queries_generated",
            query_count=planned_count,
            remaining_budget=self.query_remaining,
        )

    async def _execute_query_plan(
        self,
        plans: list[SearchQuery],
        *,
        stage_name: str,
    ) -> list[SearchHitRecord]:
        if not plans:
            self._stage(stage_name, "skipped", "no_queries")
            return []
        if self._cancelled():
            self._stage(stage_name, "skipped", "cancelled")
            return []
        if not self.search_enabled:
            for query in plans:
                query.status = "skipped"
                query.error_code = "search_engine_disabled"
            self._stage(stage_name, "skipped", "search_engine_disabled")
            return []
        if not self.configured_search:
            for query in plans:
                query.status = "skipped"
                query.error_code = "provider_not_configured"
            self._stage(stage_name, "skipped", "provider_not_configured")
            return []

        semaphore = asyncio.Semaphore(max(1, self.config.global_concurrency))
        provider_locks: dict[str, asyncio.Lock] = {
            provider.name: asyncio.Lock() for provider in self.configured_search
        }
        provider_concurrency = max(1, self.config.provider_concurrency)
        provider_semaphores: dict[str, asyncio.Semaphore] = {
            provider.name: asyncio.Semaphore(provider_concurrency)
            for provider in self.configured_search
        }

        async def execute_one(
            query: SearchQuery, provider
        ) -> tuple[SearchQuery, Any, SearchResponse | None]:
            if self._cancelled():
                return query, provider, None
            if self._expired():
                return query, provider, None
            async with semaphore:
                if self._cancelled():
                    return query, provider, None
                async with provider_semaphores[provider.name]:
                    async with provider_locks[provider.name]:
                        if self._cancelled():
                            return query, provider, None
                        if self._expired():
                            return query, provider, None
                        try:
                            response = await provider.search(
                                query.query_text,
                                limit=self.config.max_results_per_query,
                                language=self.config.search_language,
                                region=self.config.search_region,
                                context=self.context,
                            )
                            return query, provider, response
                        except asyncio.CancelledError:
                            raise
                        except Exception as exc:  # provider isolation
                            logger.warning(
                                "identity search provider %s failed: %s",
                                provider.name,
                                type(exc).__name__,
                            )
                            return (
                                query,
                                provider,
                                SearchResponse(
                                    provider=provider.name,
                                    status="unavailable",
                                    error_code=type(exc).__name__,
                                ),
                            )

        tasks = [
            asyncio.create_task(execute_one(query, provider))
            for query in plans
            for provider in self.configured_search
        ]
        gathered = await asyncio.gather(*tasks, return_exceptions=False)
        hits: list[SearchHitRecord] = []
        query_results: dict[str, list[dict[str, Any]]] = {q.query_id: [] for q in plans}
        query_success: dict[str, int] = {q.query_id: 0 for q in plans}
        query_failures: dict[str, int] = {q.query_id: 0 for q in plans}
        for query, provider, response in gathered:
            if response is None:
                status = "skipped"
                error_code = "cancelled" if self._cancelled() else "deadline_exceeded"
                query_results[query.query_id].append(
                    {
                        "provider": provider.name,
                        "status": status,
                        "error_code": error_code,
                        "result_count": 0,
                    }
                )
                if error_code == "cancelled":
                    query.status = "skipped"
                    query.error_code = "cancelled"
                elif query.status == "planned":
                    query.status = "skipped"
                    query.error_code = error_code
                continue
            count = len(response.hits)
            query_results[query.query_id].append(
                {
                    "provider": provider.name,
                    "status": response.status,
                    "error_code": response.error_code,
                    "http_status": response.http_status,
                    "retries": response.retries,
                    "cache_hit": response.cache_hit,
                    "warning": response.warning,
                    "result_count": count,
                }
            )
            if response.status in {"ok", "no_results"}:
                query_success[query.query_id] += 1
                self._mark_provider_success(
                    "search_provider",
                    provider.name,
                    status=response.status,
                    http_status=response.http_status,
                    cache_hit=response.cache_hit,
                    retries=response.retries,
                    message=response.warning,
                )
            else:
                query_failures[query.query_id] += 1
                self.partial = True
                self._mark_provider_failure(
                    "search_provider",
                    provider.name,
                    status=response.status,
                    http_status=response.http_status,
                    cache_hit=response.cache_hit,
                    retries=response.retries,
                    message=response.error_code or response.warning,
                )
                if response.status not in {"unconfigured", "disabled"}:
                    self._warn(
                        f"Search provider {provider.name} returned {response.status}"
                        + (f" ({response.error_code})" if response.error_code else ".")
                    )
            for hit in response.hits[: self.config.max_results_per_query]:
                record = SearchHitRecord(
                    provider=provider.name,
                    query_id=query.query_id,
                    query_text=query.query_text,
                    template_id=query.template_id,
                    title=hit.title,
                    url=hit.url.strip(),
                    snippet=hit.snippet,
                    rank=hit.rank,
                    provider_timestamp=hit.provider_timestamp,
                    collected_at=hit.collected_at,
                    provider_status=response.status,
                    warning=response.error_code or response.warning,
                )
                hits.append(record)

        for query in plans:
            query.provider_results = query_results.get(query.query_id, [])
            successes = query_success.get(query.query_id, 0)
            failures = query_failures.get(query.query_id, 0)
            result_count = sum(
                int(item.get("result_count") or 0)
                for item in query.provider_results
            )
            query.result_count = result_count
            if successes and failures:
                query.status = "partial"
                query.error_code = "partial_provider_failure"
            elif successes:
                query.status = "ok" if result_count else "no_results"
            else:
                query.status = "failed"
                errors = [
                    str(item.get("error_code"))
                    for item in query.provider_results
                    if item.get("error_code")
                ]
                query.error_code = errors[0] if errors else "provider_failed"
        self.search_hits.extend(hits)
        self._stage(
            stage_name,
            "completed" if hits else "no_results",
            query_count=len(plans),
            hit_count=len(hits),
        )
        return hits

    def _group_hits(self, hits: list[SearchHitRecord]) -> dict[str, list[SearchHitRecord]]:
        groups: dict[str, list[SearchHitRecord]] = {}
        for hit in hits:
            ok, reason = validate_public_url(hit.url)
            if not ok:
                self._warn(f"Skipped unsafe search result URL ({reason}).")
                continue
            canonical = canonicalize_url(hit.url)
            groups.setdefault(canonical, []).append(hit)
        return groups

    async def _process_hit_groups(
        self,
        groups: dict[str, list[SearchHitRecord]],
        *,
        stage_name: str,
        pivot: PivotCandidate | None = None,
    ) -> list[str]:
        if not groups:
            self._stage(stage_name, "skipped", "no_deduplicated_results")
            return []
        discovered_candidates: list[str] = []
        for canonical, hits in groups.items():
            if self._cancelled():
                break
            if self._expired():
                self._warn("Stopped result processing because the module deadline was reached.")
                break
            original_url = hits[0].url
            host = url_host(original_url)
            adapter = None
            if self.platform_enabled:
                adapter = self.platform_registry.for_url(original_url, self.configured_platforms)
            observation: ProfileObservation | None = self.resolved_url_observations.get(canonical)
            if adapter is not None and observation is None:
                if self.provider_fetches >= self.config.max_profile_fetches:
                    self._warn("Profile fetch budget exhausted; unverified search results remain candidates.")
                else:
                    observation = await self._fetch_profile_url(adapter, original_url)
            if observation is not None and observation.existence_state == "confirmed":
                state = self._upsert_profile_candidate(
                    observation,
                    seed_id=self._seed_for_hits(hits),
                    hits=hits,
                    pivot=pivot,
                    query_variant=self._variant_for_hits(hits),
                    stage="hit_verification",
                )
            else:
                existence_state: ExistenceState = (
                    observation.existence_state if observation is not None else "indeterminate"
                )
                state = self._upsert_search_candidate(
                    canonical_url=canonical,
                    original_url=original_url,
                    hits=hits,
                    seed_id=self._seed_for_hits(hits),
                    existence_state=existence_state,
                    pivot=pivot,
                    query_variant=self._variant_for_hits(hits),
                )
            if state is not None:
                self._attach_hit_evidence(state, hits)
                if state.candidate.candidate_id not in discovered_candidates:
                    discovered_candidates.append(state.candidate.candidate_id)
        self._stage(
            stage_name,
            "completed" if discovered_candidates else "no_results",
            result_group_count=len(groups),
            candidate_count=len(discovered_candidates),
        )
        return discovered_candidates

    def _seed_for_hits(self, hits: list[SearchHitRecord]) -> str:
        if hits:
            query = self.query_by_id.get(hits[0].query_id)
            if query:
                return query.seed_id
            if self.query_pivot_map.get(hits[0].query_id):
                pivot = self.query_pivot_map[hits[0].query_id]
                source = self.candidate_states.get(pivot.source_candidate_id)
                if source:
                    return source.candidate.seed_id
        return self.seeds[0].seed_id

    def _variant_for_hits(self, hits: list[SearchHitRecord]) -> VariantRecord | None:
        for hit in hits:
            variant = self.query_variant_map.get(hit.query_id)
            if variant is not None:
                return variant
        return None

    async def _fetch_profile_url(
        self, adapter: PlatformAdapter, url: str
    ) -> ProfileObservation:
        if self.provider_fetches >= self.config.max_profile_fetches:
            return ProfileObservation(
                platform=adapter.name,
                name=adapter.name,
                handle=None,
                display_name=None,
                bio=None,
                profile_url=url,
                existence_state="indeterminate",
                source_url=url,
                warning="profile_fetch_budget_exhausted",
            )
        self.provider_fetches += 1
        try:
            observation = await adapter.resolve_public_profile(
                url, context=self.context, config=self.config
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("platform adapter %s failed: %s", adapter.name, type(exc).__name__)
            observation = ProfileObservation(
                platform=adapter.name,
                name=adapter.name,
                handle=None,
                display_name=None,
                bio=None,
                profile_url=url,
                existence_state="unavailable",
                source_url=url,
                warning=type(exc).__name__,
            )
        self._record_platform_observation(adapter, observation)
        if observation.existence_state == "confirmed" and observation.profile_url:
            canonical = canonicalize_url(observation.profile_url)
            self.resolved_url_observations[canonical] = observation
        return observation

    async def _lookup_handle_direct(
        self, adapter: PlatformAdapter, handle: str
    ) -> ProfileObservation:
        if self.provider_fetches >= self.config.max_profile_fetches:
            self._warn("Profile fetch budget exhausted before all handle lookups completed.")
            return ProfileObservation(
                platform=adapter.name,
                name=adapter.name,
                handle=handle,
                display_name=None,
                bio=None,
                profile_url=None,
                existence_state="indeterminate",
                source_url=None,
                warning="profile_fetch_budget_exhausted",
            )
        self.provider_fetches += 1
        try:
            observation = await adapter.lookup_handle(
                handle, context=self.context, config=self.config
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("platform adapter %s failed: %s", adapter.name, type(exc).__name__)
            observation = ProfileObservation(
                platform=adapter.name,
                name=adapter.name,
                handle=handle,
                display_name=None,
                bio=None,
                profile_url=None,
                existence_state="unavailable",
                warning=type(exc).__name__,
            )
        self._record_platform_observation(adapter, observation)
        if observation.existence_state == "confirmed" and observation.profile_url:
            canonical = canonicalize_url(observation.profile_url)
            self.resolved_url_observations[canonical] = observation
        return observation

    def _record_platform_observation(
        self, adapter: PlatformAdapter, observation: ProfileObservation
    ) -> None:
        state = observation.existence_state
        if state == "confirmed":
            self._mark_provider_success(
                "platform_adapter",
                adapter.name,
                http_status=observation.http_status,
                cache_hit=observation.cache_hit,
                retries=observation.retries,
                message=observation.warning,
            )
        elif state == "not_found":
            self._mark_provider_not_found(
                "platform_adapter",
                adapter.name,
                http_status=observation.http_status,
                cache_hit=observation.cache_hit,
                retries=observation.retries,
                message=observation.warning,
            )
        else:
            self.partial = True
            self._mark_provider_failure(
                "platform_adapter",
                adapter.name,
                status=state,
                http_status=observation.http_status,
                cache_hit=observation.cache_hit,
                retries=observation.retries,
                message=observation.warning,
            )
            if state not in {"indeterminate", "invalid_result"} or observation.warning:
                self._warn(
                    f"Platform adapter {adapter.name} returned {state}"
                    + (f" ({observation.warning})." if observation.warning else ".")
                )

    # --------------------------------------------------------------- variants
    def _build_variants(self) -> dict[str, QueryPlanResult]:
        mode = str(
            self.options.get("expand_variants")
            or self.options.get("variant_mode")
            or self.config.variant_mode
            or "auto"
        ).lower()
        if mode in {"true", "yes", "1"}:
            mode = "on"
        if mode in {"false", "no", "0"}:
            mode = "off"
        max_variants = self.config.max_variants_per_seed
        if "max_variants" in self.options:
            try:
                max_variants = max(0, min(100, int(self.options["max_variants"])))
            except (TypeError, ValueError):
                pass
        field_keywords = [a.value for a in self.anchors.by_type("field_keyword")]
        allow_suffixes = bool(
            self.options.get("allow_suffixes")
            or self.options.get("allow_professional_suffixes")
        )
        numeric_suffixes = self.options.get("numeric_suffixes")
        if isinstance(numeric_suffixes, str):
            numeric_suffixes = [numeric_suffixes]
        if not isinstance(numeric_suffixes, list):
            numeric_suffixes = None
        visible_source_pattern = bool(self.options.get("visible_source_pattern"))
        allow_initials = bool(self.options.get("allow_initials"))

        variant_plans: dict[str, QueryPlanResult] = {}
        total_generated = 0
        for seed in self.seeds:
            if seed.identifier_type == "handle":
                variants = generate_handle_variants(
                    seed.normalized_value,
                    mode=mode,
                    max_variants=max_variants,
                    field_keywords=field_keywords,
                    allow_suffixes=allow_suffixes,
                    numeric_suffixes=numeric_suffixes,
                    visible_source_pattern=visible_source_pattern,
                )
            elif seed.identifier_type == "real_name":
                has_anchor = self.anchors.has_useful_anchor()
                variants = generate_name_variants(
                    seed.normalized_value,
                    has_anchor=has_anchor,
                    mode=mode,
                    max_variants=max_variants,
                    allow_initials=allow_initials,
                )
            else:
                variants = []
            self.variants_by_seed[seed.seed_id] = variants
            self._seed_variants_for_pivot[seed.seed_id] = variants
            total_generated += len(variants)
            if self.query_remaining <= 0 or not variants:
                variant_plans[seed.seed_id] = QueryPlanResult()
                if variants and self.query_remaining <= 0:
                    self._warn("Variant queries were skipped because the query budget was exhausted.")
                continue
            provider_names = [provider.name for provider in self.configured_search]
            platforms = [adapter.name for adapter in self.configured_platforms]
            plan = self._query_planner.plan_variants(
                seed=seed,
                candidate_id=seed.seed_id,
                variants=variants,
                platforms=platforms,
                provider_names=provider_names,
                remaining_budget=self.query_remaining,
                allow_site_targeting=bool(platforms),
            )
            query_variant_map: dict[str, VariantRecord] = {}
            for query in plan.queries:
                query.provider = provider_names[0] if len(provider_names) == 1 else (
                    ",".join(provider_names) if provider_names else None
                )
                # Match the query back to its variant text for provenance.
                for variant in variants:
                    if variant.value in query.query_text:
                        query_variant_map[query.query_id] = variant
                        break
                self.queries.append(query)
                self.query_by_id[query.query_id] = query
                self.query_variant_map[query.query_id] = query_variant_map.get(query.query_id)
            self.query_remaining -= len(plan.queries)
            variant_plans[seed.seed_id] = plan
        reason = None
        if total_generated == 0:
            if mode == "off":
                reason = "variant_expansion_disabled"
            elif any(seed.identifier_type == "real_name" for seed in self.seeds) and len(self.seeds) == 1 and not self.anchors.has_useful_anchor():
                reason = "unanchored_real_name_conservative"
            else:
                reason = "no_variants_generated"
        self._stage(
            "generate_variants",
            "completed" if total_generated else "skipped",
            reason=reason,
            variant_count=total_generated,
            mode=mode,
        )
        return variant_plans

    async def _run_direct_handle_lookups(
        self,
        handles: list[tuple[str, str | None, VariantRecord | None]],
        *,
        stage_name: str,
        pivot: PivotCandidate | None = None,
    ) -> list[str]:
        if not handles or not self.platform_enabled:
            self._stage(
                stage_name,
                "skipped",
                "platform_lookup_disabled" if not self.platform_enabled else "no_handles",
            )
            return []
        if not self.configured_platforms:
            self._stage(stage_name, "skipped", "no_configured_platforms")
            return []
        discovered: list[str] = []
        for handle, seed_id, variant in handles:
            if self._cancelled():
                break
            if self._expired():
                self._warn("Stopped platform lookups because the module deadline was reached.")
                break
            for adapter in self.configured_platforms:
                if self._cancelled():
                    break
                if self.provider_fetches >= self.config.max_profile_fetches:
                    self._warn("Profile fetch budget exhausted during handle lookups.")
                    self._stage(
                        stage_name,
                        "completed" if discovered else "skipped",
                        "profile_fetch_budget_exhausted",
                        handle_count=len(handles),
                    )
                    return discovered
                observation = await self._lookup_handle_direct(adapter, handle)
                if observation.existence_state != "confirmed":
                    continue
                state = self._upsert_profile_candidate(
                    observation,
                    seed_id=seed_id or self.seeds[0].seed_id,
                    hits=[],
                    pivot=pivot,
                    query_variant=variant,
                    stage="direct_lookup",
                )
                if state is not None and state.candidate.candidate_id not in discovered:
                    discovered.append(state.candidate.candidate_id)
        self._stage(
            stage_name,
            "completed" if discovered else "no_results",
            handle_count=len(handles),
            candidate_count=len(discovered),
        )
        return discovered

    # -------------------------------------------------------------- candidates
    def _next_candidate_id(self) -> str:
        self._candidate_counter += 1
        return f"cand_{self._candidate_counter}"

    def _candidate_keys_for_observation(
        self, observation: ProfileObservation
    ) -> list[str]:
        keys: list[str] = []
        if observation.platform and observation.account_id:
            keys.append(f"account:{observation.platform}:{observation.account_id}".casefold())
        if observation.profile_url:
            keys.append(f"url:{canonicalize_url(observation.profile_url)}")
        if observation.platform and observation.handle:
            keys.append(
                f"handle:{observation.platform}:{observation.handle}".casefold()
            )
        return keys

    def _find_existing_candidate(self, keys: list[str]) -> _CandidateState | None:
        for key in keys:
            candidate_id = self.candidate_key_index.get(key)
            if candidate_id and candidate_id in self.candidate_states:
                return self.candidate_states[candidate_id]
        return None

    def _register_candidate_keys(self, state: _CandidateState, keys: list[str]) -> None:
        for key in keys:
            self.candidate_key_index[key] = state.candidate.candidate_id

    def _upsert_profile_candidate(
        self,
        observation: ProfileObservation,
        *,
        seed_id: str,
        hits: list[SearchHitRecord],
        pivot: PivotCandidate | None,
        query_variant: VariantRecord | None,
        stage: str,
    ) -> _CandidateState:
        seed = self.seed_by_id.get(seed_id) or self.seeds[0]
        keys = self._candidate_keys_for_observation(observation)
        state = self._find_existing_candidate(keys)
        variants = self.variants_by_seed.get(seed_id) or self._seed_variants_for_pivot.get(seed_id) or []
        handle = observation.handle or (
            seed.normalized_value if seed.identifier_type == "handle" else None
        )
        profile_url = observation.profile_url or observation.source_url
        if state is None:
            candidate_id = self._next_candidate_id()
            generated_by = "pivot" if pivot is not None else "exact"
            transformation_rule: str | None = None
            parent_candidate_id: str | None = None
            pivot_depth = 0
            if pivot is not None:
                pivot_depth = pivot.depth
                parent_candidate_id = pivot.source_candidate_id
                transformation_rule = f"pivot_{pivot.pivot_type}"
            elif query_variant is not None:
                generated_by = "variant"
                transformation_rule = query_variant.transformation_rule
            elif seed.identifier_type == "handle" and handle:
                variant_match = next(
                    (
                        item
                        for item in variants
                        if item.value.casefold() == handle.casefold()
                    ),
                    None,
                )
                if variant_match is not None:
                    generated_by = "variant"
                    transformation_rule = variant_match.transformation_rule
            uniqueness = (
                analyze_handle(
                    handle or seed.normalized_value,
                    generated_variant=generated_by == "variant",
                )
                if (handle or seed.identifier_type == "handle")
                else None
            )
            candidate = IdentityCandidate(
                candidate_id=candidate_id,
                seed_id=seed.seed_id,
                candidate_value=handle
                or (
                    seed.normalized_value
                    if seed.identifier_type == "real_name"
                    else profile_url
                ),
                identifier_type="handle" if handle else seed.identifier_type,
                platform=observation.platform,
                profile_url=profile_url,
                generated_by=generated_by,
                transformation_rule=transformation_rule,
                parent_candidate_id=parent_candidate_id,
                pivot_depth=pivot_depth,
                uniqueness=uniqueness,
                existence_state="confirmed",
                existence_confidence=existence_confidence("confirmed"),
                discovered_by_queries=list(
                    dict.fromkeys(hit.query_id for hit in hits if hit.query_id)
                ),
                source_url=profile_url,
            )
            state = _CandidateState(candidate=candidate)
            self.candidate_states[candidate_id] = state
            self._register_candidate_keys(state, keys)
        else:
            candidate = state.candidate
            if observation.profile_url:
                candidate.profile_url = candidate.profile_url or observation.profile_url
            candidate.platform = candidate.platform or observation.platform
            candidate.source_url = candidate.source_url or observation.profile_url
            candidate.existence_state = "confirmed"
            candidate.existence_confidence = existence_confidence("confirmed")
            if observation.handle:
                host = url_host(candidate.candidate_value) if "." in candidate.candidate_value else ""
                if candidate.identifier_type != "handle" or candidate.candidate_value == host or candidate.generated_by == "search":
                    candidate.candidate_value = observation.handle
                    candidate.identifier_type = "handle"
            if pivot is not None and (pivot.depth < candidate.pivot_depth or candidate.pivot_depth == 0):
                candidate.pivot_depth = pivot.depth
                candidate.parent_candidate_id = pivot.source_candidate_id
                candidate.generated_by = "pivot"
                candidate.transformation_rule = f"pivot_{pivot.pivot_type}"
            if query_variant is not None and not candidate.transformation_rule:
                candidate.generated_by = "variant"
                candidate.transformation_rule = query_variant.transformation_rule
            for hit in hits:
                if hit.query_id and hit.query_id not in candidate.discovered_by_queries:
                    candidate.discovered_by_queries.append(hit.query_id)
            self._register_candidate_keys(state, keys)

        # Update public fields, links, observation metadata.
        candidate = state.candidate
        website, links = normalize_profile_links(
            website=observation.website,
            extra=observation.links,
            platform=observation.platform,
            handle=observation.handle,
        )
        fields = dict(observation.public_fields or {})
        fields.update(
            {
                "handle": observation.handle,
                "display_name": observation.display_name,
                "bio": observation.bio,
                "organization": observation.organization,
                "location": observation.location,
                "website": observation.website or website,
                "avatar_url": observation.avatar_url,
                "links": links,
                "account_id": observation.account_id,
                "platform": observation.platform,
                "profile_url": observation.profile_url,
                "existence_state": observation.existence_state,
                "existence_confidence": observation.existence_confidence,
            }
        )
        candidate.profile_fields = fields
        candidate.links = links
        candidate.source_url = observation.profile_url or candidate.source_url

        # Build normalized public evidence only once per profile observation/source.
        observation_source_key = f"{observation.platform}:{observation.source_url or observation.profile_url}"
        if observation_source_key not in state.observation_by_source:
            state.observation_by_source[observation_source_key] = observation
            profile_evidence = build_profile_evidence(
                candidate=candidate,
                observation=observation,
                seed=seed,
                anchors=self.anchors.all(),
                variants=variants,
            )
            # Record the profile observation reference for dedupe/updates.
            for item in profile_evidence:
                if item.evidence_type == "public_profile":
                    item.metadata.setdefault("platform_profile_fields", fields)
                    item.metadata.setdefault("profile_links", links)
                state.base_evidence.append(item)
            if observation.profile_url:
                canonical = canonicalize_url(observation.profile_url)
                self.resolved_url_observations[canonical] = observation
        if state.observation is None:
            state.observation = observation

        # Direct cross-link pivot evidence is admitted only when both endpoints verify.
        if pivot is not None and observation.existence_state == "confirmed":
            self._add_direct_cross_link_evidence(state, pivot)
        return state

    def _add_direct_cross_link_evidence(
        self, target: _CandidateState, pivot: PivotCandidate
    ) -> None:
        source_state = self.candidate_states.get(pivot.source_candidate_id)
        if not source_state or source_state.candidate.existence_state != "confirmed":
            return
        source_candidate = source_state.candidate
        target_candidate = target.candidate
        if not source_candidate.profile_url or not target_candidate.profile_url:
            return
        exists = any(
            item.evidence_type == "direct_cross_link"
            and item.metadata.get("source_candidate_id") == source_candidate.candidate_id
            and item.observed_value == target_candidate.profile_url
            for item in target.base_evidence
        )
        if exists:
            return
        target.base_evidence.append(
            EvidenceObservation(
                evidence_id=_new_id("ev"),
                candidate_id=target_candidate.candidate_id,
                evidence_type="direct_cross_link",
                observed_value=target_candidate.profile_url,
                source_name=source_candidate.platform or "public_profile",
                source_url=source_candidate.profile_url,
                source_family=source_candidate.platform or "public_profile",
                verification_status="observed",
                source_reliability=0.95,
                extraction_method="public_profile_link",
                parser_version="1",
                excerpt=pivot.excerpt,
                metadata={
                    "identity_evidence": True,
                    "match": "explicit_public_cross_link",
                    "endpoints_verified": True,
                    "source_candidate_id": source_candidate.candidate_id,
                    "source_profile_url": source_candidate.profile_url,
                    "target_profile_url": target_candidate.profile_url,
                    "pivot_id": pivot.pivot_id,
                    "pivot_depth": pivot.depth,
                },
            )
        )

    def _upsert_search_candidate(
        self,
        *,
        canonical_url: str,
        original_url: str,
        hits: list[SearchHitRecord],
        seed_id: str,
        existence_state: ExistenceState,
        pivot: PivotCandidate | None,
        query_variant: VariantRecord | None,
    ) -> _CandidateState:
        seed = self.seed_by_id.get(seed_id) or self.seeds[0]
        keys = [f"url:{canonical_url}"]
        state = self._find_existing_candidate(keys)
        if state is None:
            candidate_id = self._next_candidate_id()
            generated_by = "pivot_search" if pivot is not None else "search"
            transformation_rule = None
            parent_candidate_id = None
            pivot_depth = 0
            if pivot is not None:
                pivot_depth = pivot.depth
                parent_candidate_id = pivot.source_candidate_id
                transformation_rule = f"pivot_{pivot.pivot_type}"
            elif query_variant is not None:
                generated_by = "variant"
                transformation_rule = query_variant.transformation_rule
            host = url_host(original_url)
            candidate = IdentityCandidate(
                candidate_id=candidate_id,
                seed_id=seed.seed_id,
                candidate_value=host or original_url,
                identifier_type=seed.identifier_type,
                platform=None,
                profile_url=original_url,
                generated_by=generated_by,
                transformation_rule=transformation_rule,
                parent_candidate_id=parent_candidate_id,
                pivot_depth=pivot_depth,
                uniqueness=self.seed_uniqueness.get(seed.seed_id)
                if seed.identifier_type == "handle"
                else None,
                existence_state=existence_state,
                existence_confidence=existence_confidence(existence_state),
                discovered_by_queries=list(
                    dict.fromkeys(hit.query_id for hit in hits if hit.query_id)
                ),
                source_url=original_url,
            )
            state = _CandidateState(candidate=candidate)
            self.candidate_states[candidate_id] = state
            self._register_candidate_keys(state, keys)
        else:
            candidate = state.candidate
            candidate.existence_state = existence_state
            candidate.existence_confidence = existence_confidence(existence_state)
            candidate.discovered_by_queries = list(
                dict.fromkeys(candidate.discovered_by_queries + [h.query_id for h in hits if h.query_id])
            )
        return state

    def _attach_hit_evidence(
        self, state: _CandidateState, hits: list[SearchHitRecord]
    ) -> None:
        candidate = state.candidate
        for hit in hits:
            if hit.url not in {
                item.url for item in state.hit_provenance
            } or hit.provider not in {
                item.provider for item in state.hit_provenance if item.url == hit.url
            }:
                state.hit_provenance.append(hit)
            if hit.query_id and hit.query_id not in candidate.discovered_by_queries:
                candidate.discovered_by_queries.append(hit.query_id)
            duplicate = any(
                item.evidence_type == "search_snippet_match"
                and item.metadata.get("query_id") == hit.query_id
                and item.source_url == hit.url
                and item.source_name == hit.provider
                for item in state.base_evidence
            )
            if duplicate:
                continue
            state.base_evidence.append(
                build_search_snippet_evidence(candidate_id=candidate.candidate_id, hit=hit)
            )

    # -------------------------------------------------------------- validation
    async def _resolve_anchor_profile_urls(self) -> None:
        url_anchors = [
            anchor
            for anchor in self.anchors.all()
            if anchor.anchor_type in {"known_profile_url", "profile_url"}
        ]
        if not url_anchors:
            self._stage("resolve_known_profile_urls", "skipped", "no_known_profile_urls")
            return
        if not self.platform_enabled:
            self._stage("resolve_known_profile_urls", "skipped", "platform_lookup_disabled")
            return
        discovered: list[str] = []
        for anchor in url_anchors:
            if self._cancelled() or self._expired():
                break
            url = anchor.value
            ok, reason = validate_public_url(url)
            if not ok:
                self._warn(f"Skipped known profile URL anchor ({reason}).")
                continue
            adapter = self.platform_registry.for_url(url, self.configured_platforms)
            if adapter is None:
                self._warn("Known profile URL anchor is not supported by an enabled platform adapter.")
                continue
            observation = self.resolved_url_observations.get(canonicalize_url(url))
            if observation is None:
                observation = await self._fetch_profile_url(adapter, url)
            if observation.existence_state == "confirmed":
                state = self._upsert_profile_candidate(
                    observation,
                    seed_id=self.seeds[0].seed_id,
                    hits=[],
                    pivot=None,
                    query_variant=None,
                    stage="known_profile_url",
                )
                if state.candidate.candidate_id not in discovered:
                    discovered.append(state.candidate.candidate_id)
        self._stage(
            "resolve_known_profile_urls",
            "completed" if discovered else "no_results",
            anchor_count=len(url_anchors),
            candidate_count=len(discovered),
        )

    # ------------------------------------------------------------- attribution
    def _score_all_candidates(self) -> dict[str, list[EvidenceObservation]]:
        confirmed = [
            state
            for state in self.candidate_states.values()
            if state.candidate.existence_state == "confirmed"
        ]
        # Build fresh cross-candidate signals for the current candidate set.
        candidates = [state.candidate for state in confirmed]
        temp_evidence: dict[str, list[EvidenceObservation]] = {}
        build_cross_candidate_signals(candidates, temp_evidence)
        # Collision counts by observed handle across verified public profiles.
        handle_groups: dict[str, set[str]] = {}
        for state in confirmed:
            handle = state.candidate.profile_fields.get("handle")
            if isinstance(handle, str) and handle.strip():
                handle_groups.setdefault(handle.strip().casefold(), set()).add(
                    state.candidate.candidate_id
                )
        for state in self.candidate_states.values():
            candidate = state.candidate
            seed = self.seed_by_id.get(candidate.seed_id) or self.seeds[0]
            handle = candidate.profile_fields.get("handle")
            collision_count = 0
            if isinstance(handle, str) and handle.strip():
                collision_count = len(handle_groups.get(handle.strip().casefold(), set()))
            if seed.identifier_type == "handle":
                base_handle = (
                    handle.strip()
                    if isinstance(handle, str) and handle.strip()
                    else seed.normalized_value
                )
                candidate.uniqueness = analyze_handle(
                    base_handle,
                    collision_count=collision_count,
                    generated_variant=candidate.generated_by == "variant",
                )
            all_evidence = list(state.base_evidence) + list(
                temp_evidence.get(candidate.candidate_id, [])
            )
            result = self._attribution.score(
                candidate=candidate,
                seed=seed,
                anchors=self.anchors.all(),
                evidence=all_evidence,
                uniqueness=candidate.uniqueness,
                collision_count=collision_count,
            )
            candidate.attribution_score = result.score
            candidate.attribution_band = result.band
            candidate.scoring_factors = result.scoring_factors
            candidate.positive_evidence_ids = result.positive_evidence_ids
            candidate.negative_evidence_ids = result.negative_evidence_ids
            candidate.supporting_signal_families = result.supporting_signal_families
            candidate.independent_source_families = result.independent_source_families
            candidate.conflict_reasons = result.conflict_reasons
            candidate.model_version = result.model_version
            candidate.requires_review = result.requires_review
            candidate.quarantined = result.quarantined
            if isinstance(handle, str) and handle.strip():
                self.seed_uniqueness.setdefault(candidate.seed_id, candidate.uniqueness)
        self.final_cross_evidence = temp_evidence
        return temp_evidence

    # ----------------------------------------------------------------- pivots
    async def _run_pivots(self) -> None:
        if not bool(self.options.get("enable_pivots", True)):
            self._stage("pivot_discovery", "skipped", "pivots_disabled")
            return
        max_depth = self.config.max_pivot_depth
        if "max_pivot_depth" in self.options:
            try:
                max_depth = max(0, min(2, int(self.options["max_pivot_depth"])))
            except (TypeError, ValueError):
                pass
        if max_depth <= 0:
            self._stage("pivot_discovery", "skipped", "max_pivot_depth_zero")
            return
        max_pivots = self.config.max_pivots_per_investigation
        if "max_pivots" in self.options:
            try:
                max_pivots = max(0, min(100, int(self.options["max_pivots"])))
            except (TypeError, ValueError):
                pass
        self.pivot_manager = BoundedPivotManager(
            max_depth=max_depth,
            max_pivots=max_pivots,
            min_attribution=self.config.pivot_min_attribution,
        )
        existing_identifiers: set[str] = set()
        for state in self.candidate_states.values():
            candidate = state.candidate
            if candidate.profile_url:
                existing_identifiers.add(
                    f"profile_url:{candidate.profile_url.strip().casefold()}"
                )
            handle = candidate.profile_fields.get("handle")
            if isinstance(handle, str) and handle:
                existing_identifiers.add(f"public_handle:{handle.strip().casefold()}")
        for seed in self.seeds:
            if seed.identifier_type == "handle":
                existing_identifiers.add(f"public_handle:{seed.original_value.casefold()}")

        def admit_from(candidate_ids: list[str]) -> None:
            assert self.pivot_manager is not None
            for candidate_id in candidate_ids:
                if candidate_id in self.admitted_candidates:
                    continue
                state = self.candidate_states.get(candidate_id)
                if not state:
                    continue
                self.admitted_candidates.add(candidate_id)
                candidate = state.candidate
                if candidate.existence_state != "confirmed":
                    continue
                evidence = list(state.base_evidence) + list(
                    self.final_cross_evidence.get(candidate_id, [])
                )
                self.pivot_manager.admit(
                    source_candidate=candidate,
                    evidence=evidence,
                    existing_identifiers=existing_identifiers,
                    depth=candidate.pivot_depth,
                    source_profile_verified=True,
                )

        admit_from(list(self.candidate_states.keys()))
        if not self.pivot_manager.created:
            self._stage("pivot_discovery", "skipped", "no_eligible_pivots")
            return

        while not self._cancelled() and not self._expired():
            assert self.pivot_manager is not None
            pending = self.pivot_manager.pending()
            if not pending:
                break
            pivot = self.pivot_manager.pop()
            if pivot is None:
                break
            if pivot.depth > max_depth:
                pivot.status = "rejected"
                pivot.rejection_reason = "max_pivot_depth"
                self.pivot_rejections.append(
                    {
                        "pivot_id": pivot.pivot_id,
                        "value": pivot.value,
                        "pivot_type": pivot.pivot_type,
                        "reason": "max_pivot_depth",
                    }
                )
                continue
            before_ids = set(self.candidate_states.keys())
            self.processed_pivot_count += 1
            if pivot.pivot_type in {"profile_url", "public_handle"}:
                await self._process_profile_pivot(pivot, existing_identifiers)
            elif pivot.pivot_type in {"public_domain", "public_display_name"}:
                await self._process_search_pivot(pivot)
            else:
                pivot.status = "rejected"
                pivot.rejection_reason = "unsupported_pivot_type"
                self.pivot_rejections.append(
                    {
                        "pivot_id": pivot.pivot_id,
                        "value": pivot.value,
                        "pivot_type": pivot.pivot_type,
                        "reason": "unsupported_pivot_type",
                    }
                )
                continue
            new_ids = list(set(self.candidate_states.keys()) - before_ids)
            if new_ids:
                self._score_all_candidates()
                admit_from(new_ids)
            # When all pending pivots are at max depth, loop naturally terminates.
        if self._cancelled():
            for pivot in self.pivot_manager.pending():
                pivot.status = "skipped"
                pivot.rejection_reason = "cancelled"
            self._stage(
                "pivot_discovery",
                "skipped",
                "cancelled",
                admitted=len(self.pivot_manager.created),
                processed=self.processed_pivot_count,
            )
        else:
            self._stage(
                "pivot_discovery",
                "completed" if self.processed_pivot_count else "skipped",
                reason=None if self.processed_pivot_count else "no_pivots_processed",
                admitted=len(self.pivot_manager.created),
                processed=self.processed_pivot_count,
                max_depth=max_depth,
            )

    async def _process_profile_pivot(
        self, pivot: PivotCandidate, existing_identifiers: set[str]
    ) -> None:
        if not self.platform_enabled:
            pivot.status = "skipped"
            pivot.rejection_reason = "platform_lookup_disabled"
            return
        target_url = pivot.value
        adapter: PlatformAdapter | None = None
        handle: str | None = None
        if pivot.pivot_type == "profile_url":
            ok, reason = validate_public_url(target_url)
            if not ok:
                pivot.status = "rejected"
                pivot.rejection_reason = reason or "unsafe_url"
                self.pivot_rejections.append(
                    {
                        "pivot_id": pivot.pivot_id,
                        "value": pivot.value,
                        "pivot_type": pivot.pivot_type,
                        "reason": pivot.rejection_reason,
                    }
                )
                return
            adapter = self.platform_registry.for_url(target_url, self.configured_platforms)
            if adapter is None:
                pivot.status = "skipped"
                pivot.rejection_reason = "unsupported_platform_host"
                return
            observation = await self._fetch_profile_url(adapter, target_url)
        else:
            handle = pivot.value.lstrip("@").strip()
            if not handle or len(handle) > self.config.max_handle_length:
                pivot.status = "rejected"
                pivot.rejection_reason = "invalid_handle"
                return
            seed = self.seed_by_id.get(self.seeds[0].seed_id)
            # Use the source candidate platform adapter first, then others.
            source_state = self.candidate_states.get(pivot.source_candidate_id)
            preferred_platform = source_state.candidate.platform if source_state else None
            target_adapter = next(
                (
                    item
                    for item in self.configured_platforms
                    if item.name != preferred_platform
                ),
                self.configured_platforms[0] if self.configured_platforms else None,
            )
            if target_adapter is None:
                pivot.status = "skipped"
                pivot.rejection_reason = "no_configured_platforms"
                return
            adapter = target_adapter
            observation = await self._lookup_handle_direct(adapter, handle)
        source_state = self.candidate_states.get(pivot.source_candidate_id)
        seed_id = source_state.candidate.seed_id if source_state else self.seeds[0].seed_id
        if observation.existence_state == "confirmed":
            self._upsert_profile_candidate(
                observation,
                seed_id=seed_id,
                hits=[],
                pivot=pivot,
                query_variant=None,
                stage="pivot",
            )
            pivot.status = "processed"
        else:
            candidate = IdentityCandidate(
                candidate_id=self._next_candidate_id(),
                seed_id=seed_id,
                candidate_value=handle or target_url,
                identifier_type="handle",
                platform=adapter.name if adapter else None,
                profile_url=target_url if pivot.pivot_type == "profile_url" else observation.profile_url,
                generated_by="pivot",
                transformation_rule=f"pivot_{pivot.pivot_type}",
                parent_candidate_id=pivot.source_candidate_id,
                pivot_depth=pivot.depth,
                uniqueness=analyze_handle(handle or "") if handle else None,
                existence_state=observation.existence_state,
                existence_confidence=existence_confidence(observation.existence_state),
                discovered_by_queries=[],
                source_url=pivot.source_url,
            )
            state = _CandidateState(candidate=candidate)
            self.candidate_states[candidate.candidate_id] = state
            pivot.status = "processed"
        if existing_identifiers:
            existing_identifiers.add(f"profile_url:{target_url.strip().casefold()}")

    async def _process_search_pivot(self, pivot: PivotCandidate) -> None:
        if self.query_remaining <= 0:
            pivot.status = "skipped"
            pivot.rejection_reason = "query_budget_exhausted"
            return
        if not self.search_enabled or not self.configured_search:
            pivot.status = "skipped"
            pivot.rejection_reason = "search_provider_unavailable"
            return
        source_state = self.candidate_states.get(pivot.source_candidate_id)
        seed_id = source_state.candidate.seed_id if source_state else self.seeds[0].seed_id
        seed = self.seed_by_id.get(seed_id) or self.seeds[0]
        provider_names = [provider.name for provider in self.configured_search]
        plan = self._query_planner.plan_pivot(
            seed=seed,
            candidate_id=pivot.source_candidate_id,
            pivot_value=pivot.value,
            pivot_type=pivot.pivot_type,
            provider_names=provider_names,
            budget=min(2, self.query_remaining),
        )
        if not plan.queries:
            pivot.status = "skipped"
            pivot.rejection_reason = "no_pivot_queries"
            return
        for query in plan.queries:
            query.provider = provider_names[0] if len(provider_names) == 1 else ",".join(provider_names)
            self.queries.append(query)
            self.query_by_id[query.query_id] = query
            self.query_pivot_map[query.query_id] = pivot
        self.query_remaining -= len(plan.queries)
        hits = await self._execute_query_plan(plan.queries, stage_name="pivot_queries")
        groups = self._group_hits(hits)
        await self._process_hit_groups(groups, stage_name="pivot_hit_processing", pivot=pivot)
        pivot.status = "processed"

    # --------------------------------------------------------------- evidence
    def _convert_evidence(self) -> list[Evidence]:
        items: list[Evidence] = []
        derived_from_email = bool(self.options.get("derived_from_email"))
        origin_source = self.options.get("origin_source")
        for state in self.candidate_states.values():
            candidate = state.candidate
            all_evidence = list(state.base_evidence) + list(
                self.final_cross_evidence.get(candidate.candidate_id, [])
            )
            for observation in all_evidence:
                metadata: dict[str, Any] = {
                    **observation.metadata,
                    "identity_evidence": True,
                    "identity_candidate": True,
                    "candidate_id": candidate.candidate_id,
                    "identity_candidate_id": candidate.candidate_id,
                    "candidate_value": candidate.candidate_value,
                    "seed_id": candidate.seed_id,
                    "identifier_type": candidate.identifier_type,
                    "platform": candidate.platform,
                    "profile_url": candidate.profile_url,
                    "existence_state": candidate.existence_state,
                    "existence_confidence": candidate.existence_confidence,
                    "attribution_score": candidate.attribution_score,
                    "attribution_band": candidate.attribution_band,
                    "requires_review": candidate.requires_review,
                    "quarantined": candidate.quarantined,
                    "proposed_relationship": True,
                    "relationship_state": (
                        "quarantined_candidate"
                        if candidate.quarantined
                        else ("needs_review_candidate" if candidate.requires_review else "supported_candidate")
                    ),
                    "attribution_model_version": candidate.model_version,
                    "scoring_factors": [
                        factor.model_dump(mode="json") for factor in candidate.scoring_factors
                    ],
                    "supporting_signal_families": candidate.supporting_signal_families,
                    "independent_source_families": candidate.independent_source_families,
                    "conflict_reasons": candidate.conflict_reasons,
                    "discovered_by_queries": candidate.discovered_by_queries,
                    "transformation_rule": candidate.transformation_rule,
                    "generated_by": candidate.generated_by,
                    "parent_candidate_id": candidate.parent_candidate_id,
                    "pivot_depth": candidate.pivot_depth,
                    "source_family": observation.source_family,
                    "extraction_method": observation.extraction_method,
                    "parser_version": observation.parser_version,
                    "source_published_at": _iso(observation.source_published_at),
                    "identity_evidence_id": observation.evidence_id,
                    "identity_not_proof": True,
                }
                if candidate.uniqueness is not None:
                    metadata["uniqueness"] = candidate.uniqueness.model_dump(mode="json")
                if candidate.profile_fields and observation.evidence_type == "public_profile":
                    metadata["profile_fields"] = candidate.profile_fields
                    metadata["links"] = candidate.links
                if derived_from_email:
                    metadata["derived_from_email"] = True
                    if origin_source:
                        metadata["origin_source"] = origin_source
                if observation.evidence_type == "public_profile":
                    metadata["existence_evidence"] = True
                confidence = (
                    round(candidate.attribution_score, 4)
                    if candidate.existence_state == "confirmed"
                    else 0.15
                )
                verification_status = (
                    "unverified"
                    if observation.evidence_type == "search_snippet_match"
                    else "observed"
                )
                items.append(
                    Evidence(
                        value=observation.observed_value
                        or observation.source_url
                        or candidate.candidate_value,
                        evidence_type=observation.evidence_type,
                        source=observation.source_name,
                        source_url=observation.source_url,
                        observed_at=observation.collected_at,
                        confidence=confidence,
                        verification_status=verification_status,
                        metadata=metadata,
                    )
                )
        self._final_evidence = items
        return items

    # ------------------------------------------------------------------- run
    async def execute(self) -> ModuleResult:
        self._prepare_seeds_and_anchors()
        self._prepare_providers()

        # Stage A: exact queries, direct handle lookup, known profile URL anchors.
        self._plan_exact_queries()
        exact_queries = [
            query for query in self.queries if query.query_stage == "exact" or query.query_stage == "platform" or query.query_stage == "page_field"
        ]
        exact_hits = await self._execute_query_plan(exact_queries, stage_name="exact_queries")
        await self._resolve_anchor_profile_urls()
        exact_handles = [
            (seed.normalized_value, seed.seed_id, None)
            for seed in self.seeds
            if seed.identifier_type == "handle"
        ]
        await self._run_direct_handle_lookups(exact_handles, stage_name="exact_platform_lookup")
        await self._process_hit_groups(
            self._group_hits(exact_hits), stage_name="exact_hit_verification"
        )

        if self._cancelled():
            return self._cancelled_result()

        # Stage B: controlled variants (handle transformations / anchored names).
        variant_plans = self._build_variants()
        variant_hits: list[SearchHitRecord] = []
        for seed in self.seeds:
            plan = variant_plans.get(seed.seed_id)
            if plan and plan.queries and not self._cancelled():
                variant_hits.extend(
                    await self._execute_query_plan(plan.queries, stage_name="variant_queries")
                )
        if variant_hits and not self._cancelled():
            await self._process_hit_groups(
                self._group_hits(variant_hits), stage_name="variant_hit_verification"
            )
        if not self._cancelled():
            variant_handles: list[tuple[str, str | None, VariantRecord | None]] = []
            for seed in self.seeds:
                variants = self.variants_by_seed.get(seed.seed_id, [])
                if seed.identifier_type == "handle":
                    for variant in variants:
                        variant_handles.append((variant.value, seed.seed_id, variant))
                elif seed.identifier_type == "real_name":
                    # Name permutations become handle guesses; mark as generated variant.
                    for variant in variants:
                        variant_handles.append((variant.value, seed.seed_id, variant))
            if variant_handles:
                await self._run_direct_handle_lookups(
                    variant_handles, stage_name="variant_platform_lookup"
                )

        if self._cancelled():
            return self._cancelled_result()

        # Stage C: initial attribution scoring and quarantine.
        self._score_all_candidates()
        self._stage("attribution_scoring", "completed", candidate_count=len(self.candidate_states))

        if self._cancelled():
            return self._cancelled_result()

        # Stage D: bounded pivots.
        await self._run_pivots()
        if self._cancelled():
            return self._cancelled_result()

        # Final attribution pass to include any pivot-discovered candidates.
        self._score_all_candidates()

        evidence = self._convert_evidence()
        return self._build_result(evidence)

    def _cancelled_result(self) -> ModuleResult:
        self._score_all_candidates()
        evidence = self._convert_evidence()
        result = self._build_result(evidence, cancelled=True)
        result.status = "skipped"
        result.summary = "Identity discovery cancelled; partial observed evidence was preserved."
        return result

    # ---------------------------------------------------------------- results
    def _build_result(
        self, evidence: list[Evidence], *, cancelled: bool = False
    ) -> ModuleResult:
        candidates = sorted(
            self.candidate_states.values(),
            key=lambda state: (-state.candidate.attribution_score, state.candidate.candidate_id),
        )
        serialized_candidates = []
        for state in candidates:
            payload = state.candidate.model_dump(mode="json")
            payload["supporting_evidence_count"] = len(state.candidate.positive_evidence_ids)
            payload["contradicting_evidence_count"] = len(state.candidate.negative_evidence_ids)
            payload["warning"] = "Candidate association is evidence-backed, not proof of identity."
            serialized_candidates.append(payload)

        provider_statuses = [
            runtime.record.model_dump(mode="json")
            for runtime in sorted(
                self.provider_runtime.values(), key=lambda r: (r.record.kind, r.record.name)
            )
        ]
        provider_failures = sum(
            1
            for runtime in self.provider_runtime.values()
            if runtime.record.status
            in {"rate_limited", "timeout", "unavailable", "restricted", "invalid_result"}
        )
        verified_profiles = sum(
            1
            for state in self.candidate_states.values()
            if state.candidate.existence_state == "confirmed"
        )
        quarantined = sum(
            1 for state in self.candidate_states.values() if state.candidate.quarantined
        )
        pivots_created = (
            len(self.pivot_manager.created) if self.pivot_manager is not None else 0
        )
        counts = {
            "seeds": len(self.seeds),
            "anchors": len(self.anchors.all()),
            "queries": len(self.queries),
            "search_hits": len(self.search_hits),
            "verified_profiles": verified_profiles,
            "candidates": len(self.candidate_states),
            "quarantined_candidates": quarantined,
            "pivots": pivots_created,
            "pivots_processed": self.processed_pivot_count,
            "provider_failures": provider_failures,
            "profile_fetches": self.provider_fetches,
        }
        counts["warnings"] = len(self.warnings)

        identity_payload: dict[str, Any] = {
            "module": self.module.name,
            "input_type": self.request.input_type,
            "input_value": self.request.value,
            "seeds": [seed.model_dump(mode="json") for seed in self.seeds],
            "anchors": [anchor.model_dump(mode="json") for anchor in self.anchors.all()],
            "uniqueness": {
                seed_id: value.model_dump(mode="json")
                for seed_id, value in self.seed_uniqueness.items()
                if value is not None
            },
            "candidates": serialized_candidates,
            "queries": [query.model_dump(mode="json") for query in self.queries],
            "search_hits": [
                {
                    **hit.model_dump(mode="json"),
                    "canonical_url": canonicalize_url(hit.url),
                }
                for hit in self.search_hits
            ],
            "provider_statuses": provider_statuses,
            "pivots": (
                [pivot.model_dump(mode="json") for pivot in self.pivot_manager.queue.items]
                if self.pivot_manager is not None
                else []
            ),
            "pivot_rejections": self.pivot_rejections,
            "warnings": self.warnings,
            "search_mode": (
                "unanchored_real_name_exact_only"
                if self.unanchored_real_name
                else "standard"
            ),
            "ambiguity": "high" if self.unanchored_real_name else "standard",
            "stage_states": self.stage_states,
            "partial": self.partial and bool(self.candidate_states),
            "counts": counts,
            "model_versions": {
                "attribution": ATTRIBUTION_MODEL_VERSION,
                "uniqueness": UNIQUENESS_MODEL_VERSION,
                "query_templates": TEMPLATE_VERSION,
                "signal_weights": DEFAULT_SIGNAL_WEIGHTS,
            },
            "notes": [
                "Candidate associations are evidence-backed possibilities, not proof of identity.",
                "Search snippets are unverified and cannot independently establish a strong association.",
            ],
        }

        # Determine module status from actual outcomes.
        error_code: str | None = None
        if cancelled or self._cancelled():
            status = "skipped"
            summary = "Identity discovery cancelled."
            error_code = "cancelled"
        elif self.candidate_states:
            status = "completed"
            summary = (
                f"Identity discovery completed: {counts['seeds']} seed(s), "
                f"{counts['queries']} query plan(s), {counts['search_hits']} search hit(s), "
                f"{counts['verified_profiles']} verified profile candidate(s), "
                f"{counts['candidates']} candidate(s) ({counts['quarantined_candidates']} quarantined), "
                f"{counts['pivots_processed']} pivot(s), {counts['provider_failures']} provider failure(s)."
            )
            if self.warnings:
                summary += " " + " ".join(self.warnings[:2])
        else:
            statuses = [
                runtime.record.status
                for runtime in self.provider_runtime.values()
                if runtime.record.status
                not in {"configured", "unconfigured", "disabled"}
            ]
            any_success = any(
                runtime.record.successes > 0 or runtime.record.status == "ok"
                for runtime in self.provider_runtime.values()
            )
            if not statuses or any_success:
                status = "no_results"
                summary = (
                    f"Identity discovery found no public candidates for {counts['seeds']} seed(s) "
                    f"across {counts['queries']} query plan(s)."
                )
                if self.warnings:
                    summary += " " + " ".join(self.warnings[:2])
            elif all(s in {"rate_limited"} for s in statuses) and not any_success:
                status = "rate_limited"
                error_code = "provider_rate_limited"
                summary = "Identity providers were rate-limited and no candidates were collected."
            elif all(s in {"timeout"} for s in statuses) and not any_success:
                status = "timeout"
                error_code = "provider_timeout"
                summary = "Identity providers timed out and no candidates were collected."
            elif all(s in {"unconfigured", "disabled"} for s in statuses):
                status = "unavailable"
                error_code = "provider_not_configured"
                summary = "No identity search or platform provider is configured."
            else:
                status = "unavailable"
                error_code = "providers_unavailable"
                summary = "Identity providers were unavailable and no candidates were collected."
            if self.search_enabled and not self.configured_search and not self.candidate_states:
                status = "unavailable"
                error_code = "provider_not_configured"
                summary = "No search provider is configured and no public profile was resolved."

        return ModuleResult(
            module=self.module.name,
            status=status,
            evidence=evidence,
            summary=summary,
            error_code=error_code,
            metadata={"identity": identity_payload},
        )
