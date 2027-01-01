from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from app.modules.username.schemas import IdentityAnchor, IdentitySeed, SearchQuery
from app.modules.username.variants import VariantRecord

TEMPLATE_VERSION = "1"
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def quote_query_value(raw: str) -> str:
    """Safely quote a user/anchor value for insertion into a search query template."""
    if CONTROL_RE.search(raw):
        raise ValueError("Query values must not contain control characters.")
    cleaned = raw.strip()
    escaped = cleaned.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


@dataclass(frozen=True)
class QueryTemplate:
    template_id: str
    stage: str
    body: str
    base_priority: int
    platforms: tuple[str, ...] = ()
    requires_operator: str | None = None
    requires_argument: str | None = None
    highest_value: bool = False


# Versioned query template catalogue. Stage A exact, B platform, C page-field, D variants.
QUERY_TEMPLATES: tuple[QueryTemplate, ...] = (
    QueryTemplate("exact_handle", "exact", "{handle}", 10),
    QueryTemplate("exact_name", "exact", "{name}", 10),
    QueryTemplate("exact_name_anchor", "exact", '{name} "{anchor}"', 12, requires_argument="anchor"),
    QueryTemplate(
        "platform_github",
        "platform",
        'site:github.com {handle}',
        20,
        ("github",),
        highest_value=True,
    ),
    QueryTemplate(
        "platform_gitlab",
        "platform",
        'site:gitlab.com {handle}',
        21,
        ("gitlab",),
    ),
    QueryTemplate(
        "platform_reddit",
        "platform",
        'site:reddit.com {handle}',
        22,
        ("reddit",),
    ),
    QueryTemplate(
        "platform_stackoverflow",
        "platform",
        'site:stackoverflow.com {handle}',
        23,
        ("stackoverflow",),
    ),
    QueryTemplate(
        "platform_medium",
        "platform",
        'site:medium.com {handle}',
        24,
        ("medium",),
    ),
    QueryTemplate(
        "platform_devto",
        "platform",
        'site:dev.to {handle}',
        25,
        ("devto",),
    ),
    QueryTemplate(
        "platform_youtube",
        "platform",
        'site:youtube.com {handle}',
        26,
        ("youtube",),
    ),
    QueryTemplate(
        "page_inurl",
        "page_field",
        "inurl:{handle}",
        30,
        requires_operator="inurl",
    ),
    QueryTemplate(
        "page_intitle",
        "page_field",
        "intitle:{handle}",
        31,
        requires_operator="intitle",
    ),
    QueryTemplate(
        "page_field_keyword",
        "page_field",
        '{handle} "{anchor}"',
        32,
        requires_argument="field_keyword",
    ),
    QueryTemplate(
        "page_name_org",
        "page_field",
        '{name} "{anchor}"',
        33,
        requires_argument="organization",
    ),
    QueryTemplate(
        "page_name_domain",
        "page_field",
        '{name} "{anchor}"',
        34,
        requires_argument="domain",
    ),
    QueryTemplate(
        "exact_variant",
        "variant",
        "{variant}",
        40,
        highest_value=True,
    ),
    QueryTemplate(
        "platform_primary_variant",
        "variant",
        'site:{platform_host} "{variant}"',
        41,
        highest_value=True,
    ),
)

PLATFORM_SEARCH_HOSTS = {
    "github": "github.com",
    "gitlab": "gitlab.com",
    "reddit": "reddit.com",
    "stackoverflow": "stackoverflow.com",
    "medium": "medium.com",
    "devto": "dev.to",
    "youtube": "youtube.com",
}


@dataclass
class QueryPlanResult:
    queries: list[SearchQuery] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)


class QueryPlanner:
    """Plans versioned, quoted, prioritized search queries within a strict budget."""

    def __init__(self, template_version: str = TEMPLATE_VERSION) -> None:
        self.template_version = template_version
        self._counter = 0

    def _next_id(self) -> str:
        self._counter += 1
        return f"q_{self._counter}"

    def _render(
        self,
        template: QueryTemplate,
        *,
        values: dict[str, str],
    ) -> str | None:
        body = template.body
        try:
            return body.format(**values)
        except KeyError:
            return None

    def _query(
        self,
        *,
        template: QueryTemplate,
        text: str,
        seed: IdentitySeed,
        candidate_id: str,
        provider: str | None,
        priority: int,
        anchor_ids: list[str] | None = None,
    ) -> SearchQuery:
        return SearchQuery(
            query_id=self._next_id(),
            query_text=text,
            provider=provider,
            seed_id=seed.seed_id,
            candidate_id=candidate_id,
            template_id=template.template_id,
            query_stage=template.stage,
            priority=priority,
            anchor_ids=list(anchor_ids or []),
            template_version=self.template_version,
        )

    def plan_exact(
        self,
        *,
        seed: IdentitySeed,
        candidate_id: str,
        anchors: list[IdentityAnchor],
        platforms: Iterable[str],
        provider_names: list[str],
        budget: int,
        prior_yield: dict[str, float] | None = None,
        enabled_only_platforms: bool = True,
    ) -> QueryPlanResult:
        result = QueryPlanResult()
        if budget <= 0:
            result.skipped.append({"reason": "query_budget_exhausted", "seed_id": seed.seed_id})
            return result
        platform_list = [platform for platform in platforms if platform]
        if not enabled_only_platforms:
            platform_list = []
        provider = provider_names[0] if provider_names else None
        prior_yield = prior_yield or {}
        planned: list[tuple[int, SearchQuery]] = []
        exact_handle = quote_query_value(seed.normalized_value)
        name_value = quote_query_value(seed.normalized_value)

        def add(template: QueryTemplate, text: str, anchor_ids: list[str] | None = None) -> None:
            yield_value = prior_yield.get(template.template_id, 0.0)
            # Higher prior yield is a small tie-breaker; it is never identity evidence.
            priority = template.base_priority - min(5, int(yield_value * 5))
            planned.append(
                (
                    priority,
                    self._query(
                        template=template,
                        text=text,
                        seed=seed,
                        candidate_id=candidate_id,
                        provider=provider,
                        priority=priority,
                        anchor_ids=anchor_ids,
                    ),
                )
            )

        if seed.identifier_type == "handle":
            add(QUERY_TEMPLATES[0], exact_handle)
            for anchor in anchors:
                if anchor.anchor_type in {"real_name", "organization", "domain", "known_handle"}:
                    add(
                        QUERY_TEMPLATES[2],
                        f'{exact_handle} {quote_query_value(anchor.value)}',
                        [anchor.anchor_id],
                    )
            for template in QUERY_TEMPLATES:
                if template.stage != "platform":
                    continue
                if template.template_id == "platform_medium" and "medium" not in platform_list:
                    continue
                if not any(platform in platform_list for platform in template.platforms):
                    continue
                host = PLATFORM_SEARCH_HOSTS[template.platforms[0]]
                add(
                    template,
                    f'site:{host} {exact_handle}',
                )
            handle_inurl = seed.normalized_value.strip()
            if handle_inurl and not CONTROL_RE.search(handle_inurl):
                add(QUERY_TEMPLATES[10], f"inurl:{handle_inurl}")
                add(QUERY_TEMPLATES[11], f"intitle:{quote_query_value(seed.normalized_value)}")
            for anchor in anchors:
                if anchor.anchor_type == "field_keyword":
                    add(
                        QUERY_TEMPLATES[12],
                        f'{exact_handle} {quote_query_value(anchor.value)}',
                        [anchor.anchor_id],
                    )
        elif seed.identifier_type == "real_name":
            add(QUERY_TEMPLATES[1], name_value)
            for anchor in anchors:
                if anchor.anchor_type in {
                    "real_name",
                    "known_handle",
                    "known_profile_url",
                    "organization",
                    "school_or_company",
                    "domain",
                    "field_keyword",
                }:
                    add(
                        QUERY_TEMPLATES[2],
                        f'{name_value} {quote_query_value(anchor.value)}',
                        [anchor.anchor_id],
                    )
                if anchor.anchor_type in {"organization", "school_or_company"}:
                    add(
                        QUERY_TEMPLATES[13],
                        f'{name_value} {quote_query_value(anchor.value)}',
                        [anchor.anchor_id],
                    )
                elif anchor.anchor_type == "domain":
                    add(
                        QUERY_TEMPLATES[14],
                        f'{name_value} {quote_query_value(anchor.value)}',
                        [anchor.anchor_id],
                    )
        else:
            add(QUERY_TEMPLATES[1], name_value)

        # Sort by priority, stage, and insertion order for deterministic planning.
        stage_order = {"exact": 0, "platform": 1, "page_field": 2, "variant": 3}
        planned.sort(key=lambda item: (item[0], stage_order.get(item[1].query_stage, 9)))
        seen_texts: set[str] = set()
        for _, query in planned:
            normalized_text = " ".join(query.query_text.split()).casefold()
            if normalized_text in seen_texts:
                continue
            seen_texts.add(normalized_text)
            if len(result.queries) >= budget:
                result.skipped.append(
                    {"reason": "query_budget_exhausted", "template_id": query.template_id}
                )
                break
            result.queries.append(query)
        return result

    def plan_variants(
        self,
        *,
        seed: IdentitySeed,
        candidate_id: str,
        variants: list[VariantRecord],
        platforms: Iterable[str],
        provider_names: list[str],
        remaining_budget: int,
        allow_site_targeting: bool = True,
    ) -> QueryPlanResult:
        result = QueryPlanResult()
        if remaining_budget <= 0 or not variants:
            return result
        provider = provider_names[0] if provider_names else None
        platform_list = [platform for platform in platforms if platform]
        primary_platform = None
        if allow_site_targeting and platform_list:
            preferred = platform_list[0]
            primary_platform = PLATFORM_SEARCH_HOSTS.get(preferred, preferred)
        planned: list[tuple[int, SearchQuery]] = []
        for variant in variants:
            quoted = quote_query_value(variant.value)
            template = QUERY_TEMPLATES[15]
            priority = template.base_priority + len(planned)
            planned.append(
                (
                    priority,
                    self._query(
                        template=template,
                        text=quoted,
                        seed=seed,
                        candidate_id=candidate_id,
                        provider=provider,
                        priority=priority,
                    ),
                )
            )
            if primary_platform:
                template_b = QUERY_TEMPLATES[16]
                priority_b = template_b.base_priority + len(planned)
                planned.append(
                    (
                        priority_b,
                        self._query(
                            template=template_b,
                            text=f'site:{primary_platform} {quoted}',
                            seed=seed,
                            candidate_id=candidate_id,
                            provider=provider,
                            priority=priority_b,
                        ),
                    )
                )
        planned.sort(key=lambda item: item[0])
        for _, query in planned:
            if len(result.queries) >= remaining_budget:
                result.skipped.append(
                    {"reason": "query_budget_exhausted", "template_id": query.template_id}
                )
                break
            result.queries.append(query)
        return result

    def plan_pivot(
        self,
        *,
        seed: IdentitySeed,
        candidate_id: str,
        pivot_value: str,
        pivot_type: str,
        provider_names: list[str],
        budget: int,
    ) -> QueryPlanResult:
        result = QueryPlanResult()
        if budget <= 0:
            return result
        provider = provider_names[0] if provider_names else None
        try:
            quoted = quote_query_value(pivot_value)
        except ValueError:
            return result
        template = QueryTemplate(
            template_id=f"pivot_{pivot_type}",
            stage="pivot",
            body="{value}",
            base_priority=35,
        )
        for index in range(min(budget, 1 if pivot_type in {"profile_url", "domain"} else 2)):
            text = quoted if index == 0 else f'site:{pivot_value} "{seed.normalized_value}"'
            result.queries.append(
                self._query(
                    template=template,
                    text=text,
                    seed=seed,
                    candidate_id=candidate_id,
                    provider=provider,
                    priority=template.base_priority + index,
                )
            )
        return result
