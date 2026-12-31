# Email Intelligence Module

Implementation of the plan in `email.md`, located under `apps/api/app/modules/email/`.

## Layout

- `normalizer.py` — trims/validates email syntax, lowercases and IDNA-encodes the domain, preserves
  local-part case, builds privacy-preserving hashed cache keys, and provides a redacted log
  reference.
- `module.py` — shared `EmailResolverModule` adapter implementing the platform `IntelligenceModule`
  contract, status normalization, isolated error handling, and safe logging.
- `resolvers/http_client.py` — shared provider fetch path using the platform HTTP client, cache,
  rate limiter, bounded retries with jitter, timeout mapping, cancellation checks, response-size
  limit, and content-type validation.
- `resolvers/gravatar.py` — public Gravatar profile lookup using the MD5 email-hash endpoint.
- `resolvers/github_public.py` — GitHub public commits search (`author-email:` query), optional
  bearer token, exact commit-email mapping; never assumes account ownership.
- `resolvers/pgp.py` — OpenPGP keyserver machine-readable index lookup and exact user-ID email
  matching.
- `providers/breach_metadata.py` — optional authorized provider adapter; returns `skipped` unless
  enabled and configured, maps minimal category metadata only, and never stores raw credentials.
- `mappers/evidence_mapper.py` — converts provider responses into shared `Evidence` observations
  with source, source URL, timestamp, verification status, and confidence inputs.
- `tests/` — mocked unit tests for normalization, mapping, each resolver, the optional adapter,
  cancellation, logging redaction, caching, rate limits, timeouts, malformed responses, and partial
  failure.

## Integration

Each resolver is registered in the shared module registry and runs as an independent module under
the orchestrator's concurrency, timeout, cancellation, and failure-isolation rules. Running them as
separate modules preserves per-resolver statuses in module runs and reports.

- The planner schedules email resolvers for email input plus the platform's domain checks
  (`dns`, `mx`, `spf`, `dmarc`). The email resolvers never call domain or username modules directly.
- Email findings are merged and deduplicated by shared aggregation services. The shared confidence
  service adds rationale while preserving source attribution.
- Shared storage persists evidence, entities, and relationships; the report builder exposes them in
  `/api/v1/investigations/{id}/results`.
- With `options.follow_usernames: true`, the orchestrator may schedule the username module for the
  highest-confidence discovered public username. Follow-up evidence is marked `derived_from_email`
  and `verification_status: inferred`.

## Configuration

All settings live in `app/core/config.py` (`Settings.from_env()`). See `.env.example`. Key controls:

- `EMAIL_MODULE_ENABLED`, `EMAIL_GRAVATAR_ENABLED`, `EMAIL_GITHUB_ENABLED`, `EMAIL_PGP_ENABLED`
- `EMAIL_BREACH_METADATA_ENABLED`, `BREACH_PROVIDER_API_KEY`, `BREACH_PROVIDER_URL`
- `GITHUB_TOKEN`
- `EMAIL_HTTP_TIMEOUT_SECONDS`, `EMAIL_MAX_RETRIES`, `EMAIL_RETRY_BASE_SECONDS`
- `EMAIL_CACHE_TTL_SECONDS`, `EMAIL_MAX_RESPONSE_BYTES`
- per-provider minimum request intervals

## Testing

Tests use `httpx.MockTransport` and never depend on live third-party services:

```bash
cd apps/api && .venv/bin/python -m pytest -q
```
