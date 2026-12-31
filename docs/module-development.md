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
- Attach `Evidence` with value, evidence type, source, source URL, timestamp, confidence, and
  verification status.
- Do not store investigation-specific mutable state globally.
- Use the shared execution context; do not create unmanaged HTTP clients per request.
- Check cancellation and respect per-module timeout/concurrency enforced by the runner.
- Failures must be isolated to the module result; never terminate unrelated modules.

The current demo modules subclass `DemoModule` and return deterministic simulated evidence marked
`metadata.demo = true`. Replace `_collect` with real, documented, authorized source integrations one
module at a time, and register the module in `app/modules/registry.py`.
