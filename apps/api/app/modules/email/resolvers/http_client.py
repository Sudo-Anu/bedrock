from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.modules.email.mappers.evidence_mapper import Observation, ResolverOutcome


@dataclass
class FetchResult:
    status: str
    data: Any = None
    text: str | None = None
    http_status: int | None = None
    retries: int = 0
    cache_hit: bool = False
    error_code: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


def _content_type_matches(content_type: str, expect: str) -> bool:
    base = content_type.split(";")[0].strip().lower()
    if expect == "json":
        return base == "application/json" or base.endswith("+json")
    if expect == "text":
        return (
            base.startswith("text/")
            or base in {"application/pgp-keys", "application/octet-stream", ""}
        )
    return True


async def _sleep_or_cancel(context: Any, delay: float) -> bool:
    """Return False when cancellation happened while waiting."""
    if delay <= 0:
        return not context.is_cancelled
    try:
        await asyncio.wait_for(context.cancel_event.wait(), timeout=delay)
        return False
    except asyncio.TimeoutError:
        return not context.is_cancelled


def _retry_delay(context: Any, attempt: int, retry_after: str | None = None) -> float:
    if retry_after:
        try:
            return max(0.0, min(float(retry_after), 10.0))
        except ValueError:
            pass
    base = float(getattr(context.settings, "email_retry_base_seconds", 0.5))
    if base <= 0:
        return 0.0
    delay = base * (2**attempt)
    return min(delay * (0.5 + random.random() / 2.0), 5.0)


def _cache_store(context: Any, key: str, result: FetchResult) -> None:
    cache = getattr(context, "cache", None)
    if cache is None:
        return
    ttl = int(getattr(context.settings, "email_cache_ttl_seconds", 3600))
    if ttl <= 0:
        return
    cache.set(
        key,
        {
            "status": result.status,
            "data": result.data,
            "text": result.text,
            "http_status": result.http_status,
        },
        ttl_seconds=ttl,
    )


async def fetch_provider(
    context: Any,
    *,
    source: str,
    cache_key: str,
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    expect: str = "json",
    min_interval: float = 0.0,
    timeout: float | None = None,
    max_retries: int | None = None,
    max_bytes: int | None = None,
) -> FetchResult:
    """Shared provider fetch with cache, rate limiting, retries, size and content-type checks."""
    cache = getattr(context, "cache", None)
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            result = FetchResult(
                status=cached.get("status", "failed"),
                data=cached.get("data"),
                text=cached.get("text"),
                http_status=cached.get("http_status"),
                cache_hit=True,
                error_code=cached.get("error_code"),
            )
            if result.status == "ok" and result.data is None and result.text is None:
                return FetchResult(status="failed", error_code="cache_corrupt", cache_hit=True)
            return result

    if context.is_cancelled:
        return FetchResult(status="skipped", error_code="cancelled", cache_hit=False)

    http = getattr(context, "http", None)
    if http is None:
        return FetchResult(status="unavailable", error_code="http_client_unavailable")

    settings = context.settings
    timeout = float(timeout if timeout is not None else settings.email_http_timeout_seconds)
    max_retries = int(max_retries if max_retries is not None else settings.email_max_retries)
    max_bytes = int(max_bytes if max_bytes is not None else settings.email_max_response_bytes)
    rate_limiter = getattr(context, "rate_limiter", None)
    retries = 0

    for attempt in range(max_retries + 1):
        if context.is_cancelled:
            return FetchResult(status="skipped", error_code="cancelled", retries=retries)
        if rate_limiter is not None and min_interval > 0:
            await rate_limiter.acquire(source, min_interval)
        if context.is_cancelled:
            return FetchResult(status="skipped", error_code="cancelled", retries=retries)
        try:
            response = await http.request(
                "GET",
                url,
                headers=headers,
                params=params,
                timeout=timeout,
            )
        except httpx.TimeoutException:
            if attempt < max_retries:
                retries += 1
                if not await _sleep_or_cancel(context, _retry_delay(context, attempt)):
                    return FetchResult(status="skipped", error_code="cancelled", retries=retries)
                continue
            return FetchResult(status="timeout", error_code="request_timeout", retries=retries)
        except httpx.HTTPError:
            if attempt < max_retries:
                retries += 1
                if not await _sleep_or_cancel(context, _retry_delay(context, attempt)):
                    return FetchResult(status="skipped", error_code="cancelled", retries=retries)
                continue
            return FetchResult(status="unavailable", error_code="network_error", retries=retries)

        status = response.status_code
        http_status = status

        if 200 <= status < 300:
            content_length = response.headers.get("content-length")
            try:
                if content_length and int(content_length) > max_bytes:
                    return FetchResult(
                        status="failed",
                        http_status=http_status,
                        retries=retries,
                        error_code="response_too_large",
                    )
            except ValueError:
                pass
            if len(response.content) > max_bytes:
                return FetchResult(
                    status="failed",
                    http_status=http_status,
                    retries=retries,
                    error_code="response_too_large",
                )
            content_type = response.headers.get("content-type", "")
            if not _content_type_matches(content_type, expect):
                return FetchResult(
                    status="failed",
                    http_status=http_status,
                    retries=retries,
                    error_code="invalid_content_type",
                )
            result: FetchResult
            if expect == "json":
                try:
                    data = response.json()
                except ValueError:
                    return FetchResult(
                        status="failed",
                        http_status=http_status,
                        retries=retries,
                        error_code="invalid_json",
                    )
                result = FetchResult(
                    status="ok", data=data, http_status=http_status, retries=retries
                )
            else:
                result = FetchResult(
                    status="ok",
                    text=response.text,
                    http_status=http_status,
                    retries=retries,
                )
            _cache_store(context, cache_key, result)
            return result

        if status == 404:
            result = FetchResult(
                status="not_found", http_status=http_status, retries=retries
            )
            _cache_store(context, cache_key, result)
            return result

        if status == 429:
            if attempt < max_retries:
                retries += 1
                delay = _retry_delay(context, attempt, response.headers.get("retry-after"))
                if not await _sleep_or_cancel(context, delay):
                    return FetchResult(status="skipped", error_code="cancelled", retries=retries)
                continue
            return FetchResult(
                status="rate_limited",
                http_status=http_status,
                retries=retries,
                error_code="http_429",
            )

        if 500 <= status < 600:
            if attempt < max_retries:
                retries += 1
                if not await _sleep_or_cancel(context, _retry_delay(context, attempt)):
                    return FetchResult(status="skipped", error_code="cancelled", retries=retries)
                continue
            return FetchResult(
                status="unavailable",
                http_status=http_status,
                retries=retries,
                error_code=f"http_{status}",
            )

        if status == 403 and response.headers.get("x-ratelimit-remaining") == "0":
            return FetchResult(
                status="rate_limited",
                http_status=http_status,
                retries=retries,
                error_code="http_403_rate_limit",
            )
        if status in (401, 403):
            return FetchResult(
                status="unavailable",
                http_status=http_status,
                retries=retries,
                error_code=f"http_{status}",
            )
        if 400 <= status < 500:
            return FetchResult(
                status="failed",
                http_status=http_status,
                retries=retries,
                error_code=f"http_{status}",
            )
        return FetchResult(
            status="unavailable",
            http_status=http_status,
            retries=retries,
            error_code=f"http_{status}",
        )

    return FetchResult(status="unavailable", error_code="retry_exhausted", retries=retries)


def outcome_from_fetch(result: FetchResult, observations: list[Observation]) -> ResolverOutcome:
    if result.status == "ok":
        status = "completed" if observations else "no_results"
    elif result.status == "not_found":
        status = "no_results"
    else:
        status = result.status
    meta = {
        "retries": result.retries,
        "cache_hit": result.cache_hit,
        "http_status": result.http_status,
    }
    return ResolverOutcome(
        status=status,
        observations=observations if status == "completed" else [],
        error_code=result.error_code,
        meta=meta,
    )
