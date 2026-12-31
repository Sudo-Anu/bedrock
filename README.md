# Bedrock — Automated OSINT Platform (MVP)

Modular OSINT workspace built around a single FastAPI orchestrator and a React/TypeScript frontend.
The five input categories are wired end-to-end through the shared router, module registry, execution
context, evidence pipeline, SQLite storage, and reporting. Email investigations use the Email
Intelligence Module from `email.md` (public Gravatar, GitHub commit, OpenPGP, and optional breach
metadata resolvers); other input modules remain clearly labelled demo modules.

## Structure

```text
apps/api/   FastAPI backend, orchestrator, email resolvers, demo modules, SQLite persistence, tests
apps/web/   React + TypeScript + Tailwind frontend
docs/       Architecture, API contract, email module notes, module development notes
```

## Run locally

Backend (from `apps/api`):

```bash
uv venv .venv
uv pip install -r requirements.txt -p .venv/bin/python
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Configuration is read from environment variables; see `.env.example` for the full list. API docs:
`http://localhost:8000/docs`

Frontend (from `apps/web`):

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to `http://localhost:8000`.

Tests:

```bash
cd apps/api && .venv/bin/python -m pytest -q
cd apps/web && npm run typecheck && npm run build
```

## Modules

Modules are selected by the planner using `supported_input_types`, execution mode, and selected
options:

- `email`: `gravatar`, `github_public`, `pgp`, optional `breach_metadata`, plus orchestrator-selected
  domain checks `dns`, `mx`, `spf`, `dmarc`.
- `domain`: `dns`, `mx`, `spf`, `dmarc`
- `username`: `public_profile_search`
- `phone`: `number_metadata`
- `image`: `image_metadata`, `perceptual_hash`

Email resolver evidence is produced from real public provider responses through the shared HTTP
client, cache, per-source rate limiter, retry/timeout policy, mappers, and `Evidence` schema. The
optional breach adapter is disabled and returns `skipped` unless explicitly configured with
credentials. Email investigations can opt into orchestrator-managed username follow-up with the
request option `{"follow_usernames": true}`; follow-up findings are marked as inferred.

Domain, username, phone, and image modules remain demo modules with `metadata.demo = true`. Do not
treat demo findings as real intelligence. The orchestrator, planner, runner, evidence aggregation,
deduplication, entity/relationship graph, SQLite persistence, JSON export, cancellation, refresh,
and frontend workspace are functional.

## MVP limitations

- Only the email module calls external providers (Gravatar public profile JSON, GitHub public
  commits search, OpenPGP keyserver index, optional configured breach-metadata provider).
- Domain, username, phone, and image modules are simulated; no live DNS or breach calls are made
  for those modules.
- Authentication/authorization and retention jobs are not implemented yet (single-user local MVP).
- Image input is a filename/reference only; no file upload is processed.
- Module enable toggles in Settings are local interface preferences, not backend registry config.
- Breach metadata, when configured, is provider-reported and never includes raw credentials.

See `plan.md` and `email.md` for scope and guardrails, and `docs/email-module.md` for the email
module implementation map.
