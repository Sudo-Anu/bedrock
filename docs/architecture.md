# Architecture

The frontend talks only to `/api/v1/*`. FastAPI routes delegate to a single `InvestigationRouter`
orchestrator, which validates input, plans modules from the registry, runs them concurrently with
shared limits, aggregates evidence, and persists results in SQLite.

Request lifecycle:

1. `POST /api/v1/investigations` validates input type/format and plans modules via `Planner`.
2. The orchestrator creates an investigation + pending module runs (preserving options) and starts
   execution in the background.
3. `ModuleRunner` runs selected modules with a concurrency semaphore, per-module timeout, cancellation
   event, and failure isolation.
4. Email resolvers run through `ExecutionContext`'s shared async HTTP client, TTL cache, and
   per-source rate limiter. Provider responses are mapped into shared `Evidence` observations.
5. `aggregation` merges evidence, preserves source attribution, annotates confidence rationale, and
   computes an overall confidence score.
6. Entity and relationship services build graph records from evidence-backed findings; results,
   evidence, module runs, and execution events are persisted in SQLite.
7. For email investigations with `options.follow_usernames`, the orchestrator can schedule the
   username module for discovered public username associations; follow-up findings are inferred.
8. `GET /api/v1/investigations/{id}/results` returns a structured report with findings, entities,
   relationships, module summaries/runs, and events.

Key components:

- `app/orchestrator/router.py` — investigation lifecycle, cancellation, refresh, optional follow-up,
  seeding.
- `app/orchestrator/planner.py` — selects modules by input type, mode, and requested list.
- `app/orchestrator/runner.py` — async execution, timeouts, cancellation, per-module failure handling.
- `app/orchestrator/execution_context.py` — shared investigation context, settings, HTTP client,
  cache, rate limiter, cancellation flag, logger.
- `app/modules/registry.py` — module discovery, metadata, enabled/configured health.
- `app/modules/email/` — email normalizer, public resolvers (Gravatar, GitHub, PGP), optional
  breach metadata adapter, evidence mappers, and mocked tests.
- `app/services/` — evidence transformation, deduplication, confidence rationale, aggregation,
  entity/relationship extraction, cache/rate-limit interfaces.
- `app/storage/database.py` — SQLite schema and repository (investigations, runs, events, evidence,
  entities, relationships).
- `app/reporting/json_export.py` — structured JSON report builder.
- `app/reporting/report_builder.py` — compatibility report helper.

Frontend: React + TypeScript + Tailwind, routed pages for Overview, New Investigation,
Investigations, Investigation Detail (findings, entities/relationships, modules, events), Entities,
Reports, Module Settings, and General Settings.
