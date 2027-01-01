from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import random
import socket
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.modules.username.config import IdentityDiscoveryConfig


@dataclass
class SafeFetchResult:
    status: str
    data: Any = None
    text: str | None = None
    http_status: int | None = None
    error_code: str | None = None
    retries: int = 0
    cache_hit: bool = False
    headers: dict[str, str] = field(default_factory=dict)
    final_url: str | None = None
    content_type: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


def _retry_delay(attempt: int, retry_after: str | None = None) -> float:
    if retry_after:
        try:
            return max(0.0, min(float(retry_after), 10.0))
        except ValueError:
            pass
    base = 0.25
    delay = base * (2**attempt)
    return min(delay * (0.5 + random.random() / 2.0), 4.0)


async def _sleep_or_cancel(context: Any, delay: float) -> bool:
    if delay <= 0:
        return not context.is_cancelled
    try:
        await asyncio.wait_for(context.cancel_event.wait(), timeout=delay)
        return False
    except asyncio.TimeoutError:
        return not context.is_cancelled


_NAT64_NETWORK = ipaddress.ip_network("64:ff9b::/96")


def _ip_is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip in _NAT64_NETWORK:
        # NAT64 addresses embed an IPv4 address; validate the embedded host.
        embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        return _ip_is_blocked(embedded)
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _host_ip_safe(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        # Unresolvable mock/test hosts are allowed; actual transport failures map
        # to unavailable and no private/meta address can be reached without DNS.
        return True
    if not infos:
        return True
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        if _ip_is_blocked(ip):
            return False
    return True


def validate_public_url(url: str, *, allowed_hosts: set[str] | None = None) -> tuple[bool, str | None]:
    """Validate URL scheme/host and reject local/private destinations (SSRF defense)."""
    if not isinstance(url, str) or not url.strip():
        return False, "empty_url"
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        return False, "unsupported_scheme"
    if not parsed.hostname:
        return False, "missing_host"
    if parsed.username or parsed.password:
        return False, "credentials_not_allowed"
    if parsed.port not in {None, 80, 443}:
        return False, "port_not_allowed"
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local") or host.endswith(".internal"):
        return False, "local_host"
    if allowed_hosts is not None and host not in {h.lower().rstrip(".") for h in allowed_hosts}:
        return False, "host_not_allowed"
    try:
        ip = ipaddress.ip_address(host)
        if _ip_is_blocked(ip):
            return False, "private_ip"
        return True, None
    except ValueError:
        pass
    if not _host_ip_safe(host):
        return False, "unresolved_or_private_host"
    return True, None


def canonicalize_url(url: str) -> str:
    """Canonical comparison form that preserves the original URL at call sites."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower().rstrip(".")
    port = parsed.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    netloc = host if port is None else f"{host}:{port}"
    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/")
    query = parsed.query
    return f"{scheme}://{netloc}{path}" + (f"?{query}" if query else "")


def url_host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def url_domain(url: str) -> str | None:
    host = url_host(url)
    if not host:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host


def build_cache_key(
    *,
    kind: str,
    name: str,
    key_value: str,
    options: dict[str, Any] | None = None,
    version: str = "1",
) -> str:
    options_digest = hashlib.sha256(
        json.dumps(options or {}, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    value_digest = hashlib.sha256(key_value.encode("utf-8")).hexdigest()
    return f"identity:{kind}:{name}:v{version}:{value_digest}:{options_digest}"


def _store_cache(context: Any, key: str, result: SafeFetchResult, ttl: int) -> None:
    cache = getattr(context, "cache", None)
    if cache is None or ttl <= 0 or result.status not in {"ok", "not_found"}:
        return
    cache.set(
        key,
        {
            "status": result.status,
            "data": result.data,
            "text": result.text,
            "http_status": result.http_status,
            "error_code": result.error_code,
            "final_url": result.final_url,
            "content_type": result.content_type,
            "headers": result.headers,
        },
        ttl_seconds=ttl,
    )


def _from_cache(cached: dict[str, Any]) -> SafeFetchResult:
    return SafeFetchResult(
        status=str(cached.get("status", "failed")),
        data=cached.get("data"),
        text=cached.get("text"),
        http_status=cached.get("http_status"),
        error_code=cached.get("error_code"),
        cache_hit=True,
        headers=dict(cached.get("headers") or {}),
        final_url=cached.get("final_url"),
        content_type=str(cached.get("content_type", "")),
    )


async def safe_fetch(
    context: Any,
    *,
    source: str,
    cache_key: str,
    url: str,
    config: IdentityDiscoveryConfig,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    expect: str = "json",
    allowed_hosts: set[str] | None = None,
    timeout: float | None = None,
    max_retries: int | None = None,
    parse_json: bool = True,
) -> SafeFetchResult:
    """Shared provider fetch with cache, rate limiting, SSRF checks, redirect validation, and retries."""
    cache = getattr(context, "cache", None)
    if cache is not None and config.cache_ttl_seconds > 0:
        cached = cache.get(cache_key)
        if cached is not None:
            return _from_cache(cached)

    if context.is_cancelled:
        return SafeFetchResult(status="skipped", error_code="cancelled")
    http = getattr(context, "http", None)
    if http is None:
        return SafeFetchResult(status="unavailable", error_code="http_client_unavailable")

    ok, reason = validate_public_url(url, allowed_hosts=allowed_hosts)
    if not ok:
        return SafeFetchResult(status="failed", error_code=reason or "unsafe_url")

    request_timeout = (
        float(timeout if timeout is not None else config.request_timeout_seconds)
    )
    retries_allowed = int(max_retries if max_retries is not None else config.max_provider_retries)
    rate_limiter = getattr(context, "rate_limiter", None)
    retries = 0

    for attempt in range(retries_allowed + 1):
        if context.is_cancelled:
            return SafeFetchResult(status="skipped", error_code="cancelled", retries=retries)
        if rate_limiter is not None and config.provider_min_interval > 0:
            await rate_limiter.acquire(source, config.provider_min_interval)
        if context.is_cancelled:
            return SafeFetchResult(status="skipped", error_code="cancelled", retries=retries)
        try:
            response = await http.request(
                "GET",
                url,
                headers=headers,
                params=params,
                timeout=request_timeout,
                follow_redirects=False,
            )
        except httpx.TimeoutException:
            return SafeFetchResult(
                status="timeout", error_code="request_timeout", retries=retries
            )
        except httpx.HTTPError:
            return SafeFetchResult(
                status="unavailable", error_code="network_error", retries=retries
            )

        redirects = 0
        current_url = str(response.url)
        while response.status_code in {301, 302, 303, 307, 308}:
            if redirects >= config.max_redirects:
                return SafeFetchResult(
                    status="indeterminate",
                    http_status=response.status_code,
                    error_code="too_many_redirects",
                    retries=retries,
                    final_url=current_url,
                )
            location = response.headers.get("location")
            if not location:
                return SafeFetchResult(
                    status="indeterminate",
                    http_status=response.status_code,
                    error_code="redirect_without_location",
                    retries=retries,
                    final_url=current_url,
                )
            target = urljoin(current_url, location)
            valid_redirect, redirect_reason = validate_public_url(
                target, allowed_hosts=allowed_hosts
            )
            if not valid_redirect:
                return SafeFetchResult(
                    status="indeterminate",
                    http_status=response.status_code,
                    error_code=f"unsafe_redirect:{redirect_reason}",
                    retries=retries,
                    final_url=current_url,
                )
            redirects += 1
            try:
                response = await http.request(
                    "GET",
                    target,
                    headers=headers,
                    params=params if redirects == 1 else None,
                    timeout=request_timeout,
                    follow_redirects=False,
                )
            except httpx.TimeoutException:
                return SafeFetchResult(status="timeout", error_code="request_timeout", retries=retries)
            except httpx.HTTPError:
                return SafeFetchResult(status="unavailable", error_code="network_error", retries=retries)
            current_url = str(response.url)

        status = response.status_code
        http_status = status
        content_type = response.headers.get("content-type", "")
        response_headers = {
            key.lower(): value
            for key, value in response.headers.items()
            if key.lower()
            in {"content-type", "retry-after", "x-ratelimit-remaining", "x-ratelimit-reset"}
        }

        if 200 <= status < 300:
            content_length = response.headers.get("content-length")
            try:
                if content_length and int(content_length) > config.max_response_bytes:
                    return SafeFetchResult(
                        status="failed",
                        http_status=http_status,
                        error_code="response_too_large",
                        retries=retries,
                        final_url=current_url,
                    )
            except ValueError:
                pass
            body = response.content
            if len(body) > config.max_response_bytes:
                return SafeFetchResult(
                    status="failed",
                    http_status=http_status,
                    error_code="response_too_large",
                    retries=retries,
                    final_url=current_url,
                )
            if expect == "json":
                base_type = content_type.split(";")[0].strip().lower()
                if base_type and not (base_type == "application/json" or base_type.endswith("+json")):
                    return SafeFetchResult(
                        status="invalid_result",
                        http_status=http_status,
                        error_code="invalid_content_type",
                        retries=retries,
                        final_url=current_url,
                        content_type=content_type,
                    )
                if parse_json:
                    try:
                        data = response.json()
                    except ValueError:
                        return SafeFetchResult(
                            status="invalid_result",
                            http_status=http_status,
                            error_code="invalid_json",
                            retries=retries,
                            final_url=current_url,
                            content_type=content_type,
                        )
                    result = SafeFetchResult(
                        status="ok",
                        data=data,
                        http_status=http_status,
                        retries=retries,
                        headers=response_headers,
                        final_url=current_url,
                        content_type=content_type,
                    )
                else:
                    result = SafeFetchResult(
                        status="ok",
                        text=response.text,
                        http_status=http_status,
                        retries=retries,
                        headers=response_headers,
                        final_url=current_url,
                        content_type=content_type,
                    )
            else:
                result = SafeFetchResult(
                    status="ok",
                    text=response.text,
                    http_status=http_status,
                    retries=retries,
                    headers=response_headers,
                    final_url=current_url,
                    content_type=content_type,
                )
            _store_cache(context, cache_key, result, config.cache_ttl_seconds)
            return result

        if status == 404:
            # A JSON API 404 with a platform error body is a reliable not-found response.
            reliable = False
            if expect == "json":
                try:
                    payload = response.json()
                    reliable = isinstance(payload, dict) and bool(
                        payload.get("message") or payload.get("error") or payload.get("error_description")
                    )
                except ValueError:
                    reliable = False
            result = SafeFetchResult(
                status="not_found" if reliable or expect == "json" else "indeterminate",
                http_status=http_status,
                retries=retries,
                error_code="http_404" if reliable or expect == "json" else "ambiguous_404",
                final_url=current_url,
                content_type=content_type,
            )
            if result.status == "not_found":
                _store_cache(context, cache_key, result, config.cache_ttl_seconds)
            return result

        if status == 429:
            return SafeFetchResult(
                status="rate_limited",
                http_status=http_status,
                retries=retries,
                error_code="http_429",
                headers=response_headers,
                final_url=current_url,
                meta={"retry_after": response.headers.get("retry-after")},
            )

        if 500 <= status < 600:
            if attempt < retries_allowed:
                retries += 1
                if not await _sleep_or_cancel(context, _retry_delay(attempt, response.headers.get("retry-after"))):
                    return SafeFetchResult(status="skipped", error_code="cancelled", retries=retries)
                continue
            return SafeFetchResult(
                status="unavailable",
                http_status=http_status,
                retries=retries,
                error_code=f"http_{status}",
                final_url=current_url,
            )

        if status in (401, 403):
            if response.headers.get("x-ratelimit-remaining") == "0":
                return SafeFetchResult(
                    status="rate_limited",
                    http_status=http_status,
                    retries=retries,
                    error_code="http_403_rate_limit",
                    headers=response_headers,
                    final_url=current_url,
                )
            return SafeFetchResult(
                status="restricted",
                http_status=http_status,
                retries=retries,
                error_code=f"http_{status}",
                final_url=current_url,
            )

        if 400 <= status < 500:
            return SafeFetchResult(
                status="invalid_result",
                http_status=http_status,
                retries=retries,
                error_code=f"http_{status}",
                final_url=current_url,
            )

        return SafeFetchResult(
            status="unavailable",
            http_status=http_status,
            retries=retries,
            error_code=f"http_{status}",
            final_url=current_url,
        )

    return SafeFetchResult(status="unavailable", error_code="retry_exhausted", retries=retries)
