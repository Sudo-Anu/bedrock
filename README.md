# Bedrock — Automated OSINT Platform (MVP)

Modular OSINT workspace built around a single FastAPI orchestrator and a React/TypeScript frontend.
The five input categories are wired end-to-end through dummy modules that return clearly labelled
demo evidence so the router, storage, aggregation, and UI can be exercised without external calls.

## Structure

```text
apps/api/   FastAPI backend, orchestrator, dummy modules, SQLite persistence, tests
apps/web/   React + TypeScript + Tailwind frontend
docs/       Architecture, API contract, module development notes
```

## Run locally

Backend (from `apps/api`):

```bash
uv venv .venv
uv pip install -r requirements.txt -p .venv/bin/python
.venv/bin/uvicorn app.main:app --reload --port 8000
```

API docs: `http://localhost:8000/docs`

Frontend (from `apps/web`):

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to `http://localhost:8000`.

Tests:

```bash
cd apps/api && .venv/bin/python -m pytest -q
cd apps/web && npm run build
```

## Demo modules

Modules are selected by the planner using `supported_input_types` and execution mode:

- `email`: `gravatar`, `github_public`, `pgp`, `email_domain`
- `domain`: `dns`, `mx`, `spf`, `dmarc`
- `username`: `public_profile_search`
- `phone`: `number_metadata`
- `image`: `image_metadata`, `perceptual_hash`

All current modules return demo output labelled in metadata (`demo: true`). Do not treat demo
findings as real intelligence. The orchestrator, planner, runner, evidence aggregation, confidence
rationale, SQLite storage, JSON export, cancellation, and refresh flows are functional.

## MVP limitations

- Modules are simulated; no external providers, DNS, or breach APIs are called.
- Authentication/authorization and retention jobs are not implemented yet (single-user local MVP).
- Image input is a filename/reference only; no file upload is processed.
- Module enable toggles in Settings are local interface preferences, not backend registry config.
- `email.md` describes a standalone email intelligence engine; this workspace follows `plan.md`.

See `plan.md` for scope and guardrails.
