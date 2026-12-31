# Architecture

The frontend talks only to `/api/v1/*`. FastAPI routes delegate to a single `InvestigationRouter`
orchestrator, which validates input, plans modules from the registry, runs them concurrently with
shared limits, aggregates evidence, and persists results in SQLite.

Request lifecycle:

1. `POST /api/v1/investigations` validates input type/format and plans modules via `Planner`.
2. The orchestrator creates an investigation + pending module runs and starts execution in the background.
3. `ModuleRunner` runs selected modules with a concurrency semaphore, per-module timeout, cancellation
   event, and failure isolation.
4. `aggregation` merges evidence, preserves source attribution, annotates confidence rationale, and
   computes an overall confidence score.
5. Results, module runs, and execution events are stored in SQLite and returned to the UI.

Key components:

- `app/orchestrator/router.py` — investigation lifecycle, cancellation, refresh, seeding.
- `app/orchestrator/planner.py` — selects modules by input type and mode from registry metadata.
- `app/orchestrator/runner.py` — async execution, timeouts, cancellation, per-module failure handling.
- `app/modules/registry.py` — module discovery/metadata.
- `app/services/` — evidence transformation, deduplication, confidence rationale, aggregation, cache/rate-limit interfaces.
- `app/storage/database.py` — SQLite schema and repository.
- `app/reporting/json_export.py` — structured JSON report builder.

Frontend: React + TypeScript + Tailwind, routed pages for Overview, New Investigation,
Investigations, Investigation Detail, Entities, Reports, Module Settings, and General Settings.
