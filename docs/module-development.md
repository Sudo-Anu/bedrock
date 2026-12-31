# Module Development

Modules are independent of FastAPI and implement the common contract in `app/modules/base.py`:

```python
class Module:
    name: str
    supported_input_types: set[str]
    description: str
    category: str
    cost: str  # "low" | "medium" | "high"

    async def run(self, request: ModuleInput, context: ExecutionContext) -> ModuleResult: ...
```

Rules:

- Return `ModuleResult` with allowed statuses (`completed`, `no_results`, `skipped`, `rate_limited`,
  `timeout`, `unavailable`, `failed`).
- Attach `Evidence` with value, evidence type, source, source URL, timestamp, confidence,
  verification status, and metadata.
- Do not store investigation-specific mutable state globally.
- Use the shared execution context (`context.http`, `context.cache`, `context.rate_limiter`,
  `context.settings`, `context.cancel_event`); do not create unmanaged HTTP clients per request.
- Check cancellation and respect per-module timeout/concurrency enforced by the runner.
- Limit response size, validate content types, apply bounded retries only to retryable failures, and
  never log raw identifiers or secrets.
- Failures must be isolated to the module result; never terminate unrelated modules.
- Register modules in `app/modules/registry.py` and expose `configured`/health accurately.

The Email Intelligence Module under `app/modules/email/` is the reference implementation for real
public-source resolvers (shared HTTP fetch, caching, rate limiting, retries, cancellation, evidence
mapping, mocked tests). Other current modules subclass `DemoModule` and return deterministic
simulated evidence marked `metadata.demo = true`. Replace `_collect` with real, documented,
authorized source integrations one module at a time.
