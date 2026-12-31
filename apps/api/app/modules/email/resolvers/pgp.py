from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from urllib.parse import unquote

from app.modules.base import ModuleInput
from app.modules.email.mappers.evidence_mapper import ResolverOutcome, map_pgp_entries
from app.modules.email.module import EmailResolverModule
from app.modules.email.normalizer import EmailAddress, cache_key
from app.modules.email.resolvers.http_client import fetch_provider, outcome_from_fetch

if TYPE_CHECKING:
    from app.orchestrator.execution_context import ExecutionContext


def _parse_epoch(value: str | None) -> datetime | str | None:
    if not value:
        return None
    try:
        stamp = int(value)
    except ValueError:
        return value
    if stamp <= 0:
        return None
    try:
        return datetime.fromtimestamp(stamp, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return value


def parse_pgp_index(text: str, keyserver_url: str) -> list[dict]:
    """Parse a keyserver machine-readable index response into user-ID entries."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return []
    if not any(line.startswith(("info:", "pub:", "uid:", "fpr:")) for line in lines):
        raise ValueError("Malformed keyserver response")
    entries: list[dict] = []
    current: dict | None = None
    for line in lines:
        parts = line.split(":")
        kind = parts[0]
        if kind == "info":
            continue
        if kind == "pub":
            if len(parts) < 5:
                raise ValueError("Malformed pub record")
            key_id = parts[1] if len(parts) > 1 else None
            created = _parse_epoch(parts[4] if len(parts) > 4 else None)
            expires = _parse_epoch(parts[5] if len(parts) > 5 else None)
            current = {
                "key_id": key_id,
                "fingerprint": None,
                "created_at": created,
                "expires_at": expires,
            }
            continue
        if kind == "fpr":
            if current is not None:
                fingerprint = next(
                    (part for part in reversed(parts[1:]) if part.strip()), None
                )
                if fingerprint and all(ch in "0123456789ABCDEFabcdef" for ch in fingerprint):
                    current["fingerprint"] = fingerprint
            continue
        if kind == "uid":
            if len(parts) < 2:
                raise ValueError("Malformed uid record")
            if current is None:
                raise ValueError("uid record without pub record")
            uid = unquote(parts[1]).strip()
            if not uid:
                continue
            key_id = current.get("key_id")
            source_url = (
                f"{keyserver_url.rstrip('/')}/pks/lookup?op=get&search=0x{key_id}"
                if key_id
                else None
            )
            entries.append(
                {
                    "uid": uid,
                    "key_id": key_id,
                    "fingerprint": current.get("fingerprint"),
                    "created_at": current.get("created_at"),
                    "expires_at": current.get("expires_at"),
                    "keyserver": keyserver_url,
                    "source_url": source_url,
                }
            )
            continue
    return entries


class PGPModule(EmailResolverModule):
    name = "pgp"
    description = "Public OpenPGP identity resolver (keyserver index)."
    cost = "low"
    version = "1"

    def is_enabled(self, settings) -> bool:
        return bool(settings.email_module_enabled and settings.email_pgp_enabled)

    async def resolve(
        self,
        email: EmailAddress,
        request: ModuleInput,
        context: ExecutionContext,
    ) -> ResolverOutcome:
        settings = context.settings
        keyserver = settings.email_pgp_keyserver_url.rstrip("/")
        result = await fetch_provider(
            context,
            source="pgp",
            cache_key=cache_key(self.name, email.normalized, self.version, request.options),
            url=f"{keyserver}/pks/lookup",
            params={"op": "index", "options": "mr", "search": email.normalized},
            headers={"Accept": "text/plain", "User-Agent": "Bedrock-OSINT/0.1"},
            expect="text",
            min_interval=float(settings.email_pgp_min_interval),
        )
        meta = {
            "retries": result.retries,
            "cache_hit": result.cache_hit,
            "http_status": result.http_status,
        }
        if result.status == "ok":
            try:
                entries = parse_pgp_index(result.text or "", keyserver)
            except ValueError:
                return ResolverOutcome(status="failed", error_code="malformed_response", meta=meta)
            observations = map_pgp_entries(entries, email.normalized)
            return outcome_from_fetch(result, observations)
        return outcome_from_fetch(result, [])


__all__ = ["PGPModule", "parse_pgp_index"]
