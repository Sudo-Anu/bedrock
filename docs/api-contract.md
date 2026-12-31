# API Contract (v1)

Base path: `/api/v1`

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/investigations` | Create and start an investigation |
| GET | `/investigations` | List investigations |
| GET | `/investigations/{id}` | Investigation detail with module runs |
| GET | `/investigations/{id}/results` | Aggregated report/results |
| GET | `/investigations/{id}/events` | Execution events (`?after_id=`) |
| POST | `/investigations/{id}/cancel` | Request cancellation |
| POST | `/investigations/{id}/refresh` | Re-run selected or all enabled modules |
| GET | `/modules` | Registered modules and metadata |
| GET | `/health` | Application health |

Create request:

```json
{
  "input_type": "email",
  "value": "analyst@example.com",
  "mode": "standard",
  "modules": [],
  "options": {
    "follow_usernames": true
  }
}
```

`input_type` is one of `email`, `domain`, `username`, `phone`, `image`. `mode` is `quick`,
`standard`, or `custom`. An empty `modules` list lets the planner choose the appropriate modules.
Email investigations accept `options.follow_usernames` to let the orchestrator schedule the username
module when a public username association is discovered.

Module metadata from `GET /modules` includes `name`, `description`, `category`,
`supported_input_types`, `cost`, `enabled`, `configured`, `health` (`operational`, `unconfigured`,
or `disabled`), and `demo` (true for simulated modules).

Module statuses: `pending`, `running`, `completed`, `no_results`, `skipped`, `rate_limited`,
`timeout`, `unavailable`, `failed`.
Investigation statuses: `pending`, `running`, `completed`, `partial`, `failed`, `cancelled`.

Results report includes `summary`, `modules`, `findings`, `entities`, `relationships`, `module_runs`,
and `events`. Each finding retains `value`, `evidence_type`, `source`, `source_url`, `observed_at`,
`confidence` (0–1), `verification_status` (`observed`, `verified`, `reported`, `single_source`,
`inferred`, `unverified`), and `metadata` (including `confidence_rationale`, `sources`, `demo`).
Relationships retain subject/predicate/object entity references, evidence type, source attribution,
confidence, verification status, and observation timestamp.
