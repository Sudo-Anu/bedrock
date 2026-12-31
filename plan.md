# Automated OSINT Platform — Development Plan

**Document type:** Engineering development plan  
**Status:** Proposed  
**Version:** 1.0  
**Primary objective:** Build a modular, resource-efficient OSINT web application with a unified backend orchestrator and independent intelligence modules.

---

## 1. Product Vision

Build a professional OSINT workspace that accepts one or more investigation inputs and coordinates the appropriate intelligence modules through a single backend entry point.

The platform will support these initial investigation types:

1. Email intelligence
2. Domain intelligence
3. Username intelligence
4. Phone-number intelligence
5. Image intelligence

The application should produce structured, traceable findings rather than a collection of unverified guesses. Every finding must retain its source, collection time, evidence type, and confidence assessment.

### Product principles

- **Modular:** Each intelligence function is independently testable and replaceable.
- **Orchestrated:** The frontend communicates with one backend API; the orchestrator dispatches work to modules.
- **Resource-aware:** Run only the modules relevant to the submitted input; reuse shared data and connections; avoid duplicate work.
- **Evidence-first:** Preserve source attribution and distinguish observed facts from inferred relationships.
- **Privacy-conscious:** Minimize retained personal data, protect investigation records, and make retention configurable.
- **Extensible:** New modules should be addable without changing the frontend or rewriting the orchestrator.

### MVP success criteria

The MVP is complete when a user can create an investigation, select a supported input type, run the relevant modules, view evidence-backed results, inspect source details, and export a structured report.

---

## 2. Scope and Guardrails

### In scope

- Publicly accessible information and documented APIs.
- Domain DNS and email-authentication posture.
- Public profile and identifier associations.
- User-provided images and consent-based image analysis.
- Authorized phone-number metadata lookups, such as numbering-plan validity and country/region metadata.
- Breach-exposure metadata from legitimate providers and authorized datasets.
- Evidence provenance, confidence, deduplication, and reporting.
- Rate-limit-aware collection and transparent module statuses.

### Out of scope for the MVP

- Accessing private accounts or non-public records.
- Extracting private account-recovery hints or masked recovery contact details.
- Testing whether arbitrary addresses or phone numbers are registered with third-party services.
- Bypassing CAPTCHAs, authentication, access controls, rate limits, or service restrictions.
- Undocumented mobile endpoints or scraping that violates a service's terms.
- Face recognition or identifying a person from an image.
- Collecting or exposing sensitive personal data without a lawful, authorized basis.

The platform must not present a possible match as a confirmed identity. Investigations should be limited to legitimate, authorized purposes.

---

## 3. High-Level Architecture

### 3.1 Architectural rule

The frontend calls a single application backend. The backend exposes a small set of API routes and delegates execution to a central **Investigation Router / Orchestrator**. The orchestrator validates the request, selects the required modules, manages execution, consolidates results, and returns a consistent response.

The router is an orchestration layer, not a place to implement source-specific logic.

```text
                         WEB FRONTEND
                              |
                              | HTTPS / JSON
                              v
                    APPLICATION BACKEND
                              |
                    API ROUTER / CONTROLLER
                              |
                              v
                 INVESTIGATION ORCHESTRATOR
                    /       |        \
                   /        |         \
                  v         v          v
             EMAIL       DOMAIN     USERNAME
             MODULE      MODULE      MODULE
                  \         |          /
                   \        |         /
                    v       v        v
                     PHONE / IMAGE MODULES
                              |
                              v
                    SHARED CORE SERVICES
              Evidence | Confidence | Deduplication
              Cache | Rate Limits | Source Registry
                              |
                              v
                     STORAGE / REPORTING
                  SQLite (MVP) | JSON Export
```

### 3.2 Request lifecycle

1. Frontend submits an investigation request.
2. API validates authentication, input type, input format, and user permissions.
3. Orchestrator creates an investigation ID and execution context.
4. Router selects only the modules applicable to the input and requested depth.
5. Modules execute independently under shared concurrency, timeout, and rate-limit policies.
6. Each module returns a standardized result.
7. Aggregator normalizes, deduplicates, and links evidence.
8. Confidence service scores findings and records the scoring rationale.
9. Results are persisted and returned to the frontend.
10. Frontend renders progress, findings, source details, and export options.

### 3.3 Backend design constraints

- One shared HTTP client lifecycle per worker/process where appropriate.
- No module creates an unmanaged HTTP client for every request.
- Module-specific concurrency and timeout settings.
- Global concurrency limits to protect CPU, memory, network, and third-party services.
- Per-source rate limiting and backoff.
- Cancellation support for user-cancelled investigations.
- Idempotency or cache checks to avoid repeating equivalent work.
- A module failure must not fail unrelated modules.
- Do not run every module by default; use an explicit execution plan.

---

## 4. Proposed Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React + TypeScript | Application UI |
| Styling | Tailwind CSS + design tokens | Consistent visual system |
| UI primitives | shadcn/ui or Radix UI | Accessible, composable controls |
| Icons | Lucide | Consistent iconography |
| Charts | Recharts, only where useful | Investigation metrics |
| Backend | Python 3.11+ / FastAPI | API and application services |
| Async execution | asyncio | Concurrent module execution |
| HTTP | httpx | Shared async HTTP transport |
| Schemas | Pydantic | Input/output validation |
| DNS | dnspython | DNS and mail-domain checks |
| Phone metadata | phonenumbers | Number parsing and numbering-plan metadata |
| Image processing | Pillow | Safe image metadata and preprocessing |
| Storage | SQLite for MVP | Investigations, evidence, module runs |
| Tests | pytest / pytest-asyncio | Automated tests |
| API docs | FastAPI OpenAPI | Backend contract |

**Dependency policy:** Keep the initial dependency set small. Add a package only when a concrete module needs it. Pin production dependencies and record their licenses.

---

## 5. Repository Structure

Use a monorepo initially so the frontend and backend can evolve together while remaining separate applications.

```text
automated-osint/
├── apps/
│   ├── web/
│   │   ├── src/
│   │   │   ├── app/
│   │   │   ├── components/
│   │   │   ├── features/
│   │   │   │   ├── investigations/
│   │   │   │   ├── email/
│   │   │   │   ├── domain/
│   │   │   │   ├── username/
│   │   │   │   ├── phone/
│   │   │   │   └── image/
│   │   │   ├── hooks/
│   │   │   ├── lib/
│   │   │   ├── styles/
│   │   │   └── types/
│   │   └── package.json
│   │
│   └── api/
│       ├── app/
│       │   ├── api/
│       │   │   ├── routes/
│       │   │   └── dependencies.py
│       │   ├── core/
│       │   │   ├── config.py
│       │   │   ├── logging.py
│       │   │   └── security.py
│       │   ├── orchestrator/
│       │   │   ├── router.py
│       │   │   ├── planner.py
│       │   │   ├── runner.py
│       │   │   └── execution_context.py
│       │   ├── modules/
│       │   │   ├── base.py
│       │   │   ├── registry.py
│       │   │   ├── email/
│       │   │   ├── domain/
│       │   │   ├── username/
│       │   │   ├── phone/
│       │   │   └── image/
│       │   ├── services/
│       │   │   ├── evidence.py
│       │   │   ├── confidence.py
│       │   │   ├── aggregation.py
│       │   │   ├── deduplication.py
│       │   │   ├── cache.py
│       │   │   └── rate_limiter.py
│       │   ├── storage/
│       │   │   ├── database.py
│       │   │   ├── models.py
│       │   │   └── repositories/
│       │   ├── reporting/
│       │   │   ├── json_export.py
│       │   │   └── report_builder.py
│       │   └── main.py
│       └── tests/
│
├── docs/
│   ├── architecture.md
│   ├── api-contract.md
│   └── module-development.md
├── .env.example
├── .gitignore
└── README.md
```

Keep module implementations independent of FastAPI. A module should be callable from a CLI test, a unit test, or the orchestrator without needing an HTTP request object.

---

## 6. Unified Module Contract

Every intelligence module must implement the same interface. The registry discovers available modules and the planner determines which ones are applicable.

### 6.1 Input model

```python
from pydantic import BaseModel
from typing import Any

class ModuleInput(BaseModel):
    investigation_id: str
    input_type: str
    value: str
    options: dict[str, Any] = {}
```

### 6.2 Evidence model

```python
from datetime import datetime
from pydantic import BaseModel, Field

class Evidence(BaseModel):
    value: str
    evidence_type: str
    source: str
    source_url: str | None = None
    observed_at: datetime
    confidence: float = Field(ge=0.0, le=1.0)
    verification_status: str
    metadata: dict = {}
```

### 6.3 Module result

```python
class ModuleResult(BaseModel):
    module: str
    status: str
    evidence: list[Evidence] = []
    summary: str | None = None
    duration_ms: int = 0
    error_code: str | None = None
```

Allowed statuses:

- `completed`
- `no_results`
- `skipped`
- `rate_limited`
- `timeout`
- `unavailable`
- `failed`

### 6.4 Module interface

```python
from typing import Protocol

class IntelligenceModule(Protocol):
    name: str
    supported_input_types: set[str]

    async def run(
        self,
        request: ModuleInput,
        context: "ExecutionContext",
    ) -> ModuleResult:
        ...
```

The execution context should provide shared HTTP transport, configuration, logger, cache access, rate-limit access, and cancellation state. Modules must not store investigation-specific mutable state globally.

---

## 7. Intelligence Modules and Responsibilities

### 7.1 Email intelligence

**Purpose:** Find publicly documented associations and email-domain information.

Initial modules:

- Gravatar public profile resolver.
- Public GitHub commit association resolver, using supported interfaces.
- Public PGP identity resolver.
- Email syntax and domain classification.
- Authorized breach-metadata provider integration.

Outputs:

- Publicly associated usernames and display names.
- Public profile references.
- Publicly associated email identifiers where legitimately exposed.
- Avatar URL references where publicly available.
- Domain/provider classification.
- Evidence and source attribution.

Do not implement third-party account registration checks or private recovery-hint extraction.

### 7.2 Domain intelligence

**Purpose:** Assess a domain's public infrastructure and email-security posture.

Initial modules:

- DNS A/AAAA lookup.
- MX lookup.
- NS lookup.
- SPF record inspection.
- DMARC record inspection.
- Basic domain classification.

Outputs:

- DNS records and TTLs.
- Mail-provider information where it can be reasonably identified.
- SPF/DMARC policy observations.
- Configuration warnings with explanations.
- Lookup timestamp and source details.

### 7.3 Username intelligence

**Purpose:** Investigate a user-supplied or evidence-derived username against public sources.

Initial capabilities:

- Search selected public platforms through documented APIs or permitted public interfaces.
- Retrieve public profile metadata.
- Record exact profile URLs.
- Distinguish exact matches from fuzzy or inferred matches.
- Preserve the origin of the username.

Do not use username existence checks to enumerate private accounts. A matching username alone is not proof that two profiles belong to the same person.

### 7.4 Phone-number intelligence

**Purpose:** Parse and describe a phone number using legitimate numbering metadata and authorized data sources.

Initial capabilities:

- Normalize to E.164 where possible.
- Validate parsing against numbering-plan metadata.
- Identify country calling code and numbering region.
- Identify number type when supported by metadata.
- Support optional authorized carrier/provider lookup.

Outputs must clearly distinguish numbering-plan metadata from live subscriber, ownership, location, or availability information. Do not attempt subscriber discovery or private account enumeration.

### 7.5 Image intelligence

**Purpose:** Analyze a user-provided image safely and collect non-identifying technical/public context.

Initial capabilities:

- File type and size validation.
- Image dimensions, format, and metadata inspection.
- EXIF metadata display with a privacy warning.
- Cryptographic file hash.
- Perceptual hash for duplicate detection within the user's authorized investigation dataset.
- Optional reverse-image search integration only through a permitted provider and explicit user action.

Do not identify a person, infer sensitive traits, or perform face recognition. Strip metadata from exported/shareable copies by default unless the user explicitly chooses otherwise.

---

## 8. Orchestrator and Resource Management

The orchestrator is the central execution controller. It should not contain source-specific collection logic.

### 8.1 Responsibilities

- Validate the investigation request.
- Create an execution plan.
- Select modules by input type and user-selected options.
- Enforce global and per-module concurrency.
- Apply timeouts and rate limits.
- Reuse shared HTTP connections.
- Consult cache before making repeat requests.
- Collect module results independently.
- Support cancellation and partial completion.
- Send results to the aggregation pipeline.

### 8.2 Execution planning

Example: an email investigation should select email modules and relevant domain checks. It should not invoke phone or image modules.

```python
MODULE_MAP = {
    "email": ["gravatar", "github_public", "pgp", "email_domain"],
    "domain": ["dns", "mx", "spf", "dmarc"],
    "username": ["public_profile_search"],
    "phone": ["number_metadata"],
    "image": ["image_metadata", "perceptual_hash"],
}
```

This map is illustrative. The production planner should use module metadata from the registry rather than maintain a second hard-coded source of truth.

### 8.3 Resource controls

- Global maximum concurrent investigations.
- Per-investigation module concurrency.
- Per-source request limits.
- Connection pooling and explicit connection limits.
- Connect/read/write/pool timeouts.
- Exponential backoff with jitter for retryable failures.
- Bounded retries; do not retry permanent errors.
- Cache keys based on normalized input, module, options, and relevant module version.
- Cache TTL based on data type and source policy.
- Request cancellation when an investigation is cancelled.
- File-size and processing-time limits for image uploads.

### 8.4 Execution modes

- **Quick:** Only low-cost, high-signal modules.
- **Standard:** All enabled modules appropriate to the input.
- **Custom:** User selects available modules.
- **Refresh:** Re-run expired or explicitly selected module results.

Do not expose internal rate-limit bypasses or unrestricted concurrency controls in the UI.

---

## 9. Evidence, Aggregation, and Confidence

### 9.1 Evidence-first storage

Store every observation with:

- Entity and entity type.
- Evidence type and value.
- Source/module.
- Source URL or provider reference.
- Collection timestamp.
- Verification status.
- Confidence score and scoring rationale.
- Investigation ID.

Never overwrite conflicting evidence simply because a newer result differs. Preserve both observations and mark the conflict.

### 9.2 Confidence model

Confidence is an assessment of the evidence supporting a specific relationship, not a probability that a person has been identified.

Consider:

1. Directness of the association.
2. Source reliability.
3. Independent corroboration.
4. Freshness.
5. Ambiguity and conflicting evidence.

Do not increase confidence by counting repeated results from the same underlying source. Store the scoring factors so scores can be reviewed and recalibrated.

### 9.3 Deduplication

- Normalize emails and domains before comparison.
- Normalize usernames without discarding their original casing.
- Normalize phone numbers to E.164 where valid.
- Use cryptographic hashes for exact image-file matching.
- Use perceptual hashes only for approximate image similarity.
- Preserve all source references when equivalent evidence is merged.

---

## 10. Storage Design

SQLite is the initial persistence layer. Use migrations and repository abstractions so a future database change does not require rewriting modules.

Suggested tables:

| Table | Purpose |
|---|---|
| investigations | Investigation metadata and status |
| entities | Email, domain, username, phone, image references |
| evidence | Source-backed observations |
| relationships | Evidence-backed entity links |
| module_runs | Module execution status and timing |
| module_registry | Module configuration and availability |
| cache_entries | Reusable results with expiry |
| audit_events | Security-relevant user and system actions |

### Data lifecycle

- Store only what the investigation needs.
- Configure retention and deletion policies.
- Avoid logging raw emails, phone numbers, uploaded image contents, or API secrets.
- Protect stored investigations with access controls.
- Keep API keys in environment variables or a secret manager, never in source control.
- Provide deletion of an investigation and its associated stored data.

---

## 11. User Interface and Visual Design Direction

### 11.1 Design objective

Create a polished, professional investigation workspace that feels like a mature analyst tool—not a generic AI-generated SaaS dashboard.

Use a restrained visual language inspired by established professional products and design systems such as Linear, Stripe Dashboard, and IBM Carbon. Treat these as references for hierarchy, density, interaction quality, and consistency; do not copy their branding or exact screens.

### 11.2 Visual principles

- Strong typographic hierarchy and consistent spacing.
- Neutral surfaces with one restrained accent color.
- Dense but readable data tables.
- Clear status indicators and restrained use of color.
- Consistent alignment and predictable component behavior.
- Purposeful empty states with useful next actions.
- Realistic sample data in development, not decorative placeholder metrics.
- Minimal gradients, glow effects, glassmorphism, oversized rounded cards, and ornamental animations.
- No emoji as interface icons; use a consistent icon set.
- Avoid a dashboard made entirely of cards. Prefer tables, split panes, tabs, and focused detail panels where they suit the data.

### 11.3 Suggested application layout

**Global shell**

- Collapsible left navigation.
- Top bar with global search, current workspace, and user controls.
- Main content area with clear page title and contextual actions.
- Consistent page width and responsive behavior.

**Primary navigation**

1. Overview
2. New Investigation
3. Investigations
4. Entities
5. Reports
6. Settings

**Investigation workspace**

- Left: investigation input, selected modules, execution controls.
- Center: findings grouped by entity and evidence type.
- Right: selected finding details, source, timestamps, confidence rationale.
- Top: investigation status, progress, and export action.

### 11.4 Main screens

| Screen | Required content |
|---|---|
| Overview | Recent investigations, activity, module health, usage summary |
| New Investigation | Input type selector, validated input, execution mode, module selection |
| Investigation Detail | Progress, findings, evidence, relationships, source details |
| Entity Detail | Known identifiers and evidence-backed relationships |
| Reports | Exportable investigation reports and history |
| Module Settings | Enabled modules, provider configuration, limits, health |
| General Settings | Retention, privacy, theme, account/security settings |

### 11.5 UI quality requirements

- Keyboard-accessible navigation and controls.
- Visible focus states and semantic labels.
- Loading, empty, partial-result, error, and rate-limited states.
- Responsive layout for desktop and tablet.
- Tables with sorting, filtering, and pagination where appropriate.
- Tooltips for technical terms, confidence, and source statuses.
- Confirmation before destructive actions.
- No fake progress percentages; show actual module states.
- Use skeletons only where they improve perceived loading, not as decoration.

### 11.6 Design reference research

The visual direction below is based on established design-system guidance and current product-interface recommendations. Use the references as principles, not as templates to copy.

- **OpenAI — Designing delightful frontends:** https://developers.openai.com/blog/designing-delightful-frontends-with-gpt-5-4  
  Particularly relevant to operational workspaces: calm surface hierarchy, strong typography and spacing, restrained color, dense but readable information, minimal chrome, and avoiding dashboard-card mosaics or decorative gradients.

- **IBM Carbon Design System:** https://carbondesignsystem.com/  
  Reference for enterprise information architecture, accessibility, data tables, status communication, and consistent component behavior.

- **Linear:** https://linear.app/  
  Reference for compact navigation, restrained product surfaces, keyboard-friendly workflows, and clear information hierarchy.

- **Refactoring UI:** https://www.refactoringui.com/  
  Practical guidance on typography, spacing, hierarchy, alignment, and choosing layouts based on the content rather than defaulting to generic card grids.

- **Tailwind CSS documentation:** https://tailwindcss.com/docs  
  Reference for implementing a consistent token-based styling system.

- **shadcn/ui:** https://ui.shadcn.com/  
  Reference and component foundation for accessible, composable interface elements.

**Design decisions derived from this research:**

1. Start with the investigation workflow and its real data, not a decorative dashboard shell.
2. Use navigation, a primary work area, and a contextual inspector where the task benefits from that structure.
3. Prefer tables, lists, tabs, and split panes for evidence-heavy screens; use cards only when a card is the appropriate interaction or content unit.
4. Establish hierarchy through type, alignment, spacing, and contrast before adding borders, shadows, or color.
5. Use one restrained accent for primary actions and selection; reserve semantic colors for meaningful states.
6. Design realistic populated, sparse, long-text, loading, error, and partial-result states before declaring a screen complete.
7. Evaluate the interface by whether an analyst can quickly answer: what was found, where did it come from, when was it observed, and how strong is the evidence?

These are design and implementation references, not requirements to reproduce any particular product.

### 11.7 UI implementation brief

Use the following brief when designing screens or asking a design assistant to produce a first-pass UI:

> Design a professional desktop-first OSINT investigation workspace for technical analysts. The interface should feel like a carefully designed, established developer or enterprise product—not a generic AI-generated SaaS dashboard.
>
> Use a restrained neutral palette, precise typography, disciplined spacing, strong alignment, subtle borders, and a single controlled accent color. Prioritize information hierarchy, readable dense data, accessible contrast, and consistent interaction patterns.
>
> Use a persistent but compact sidebar, a minimal top navigation, focused page titles, useful filters, well-designed tables, split-pane investigation views, and contextual detail panels. Findings must show source attribution, timestamps, verification state, and confidence rationale. Show real module execution states, including partial completion, timeout, rate limiting, and failure.
>
> Avoid excessive cards, giant headings, decorative gradients, neon glows, glassmorphism, oversized rounded corners, arbitrary charts, floating blobs, emoji icons, and meaningless metrics. Do not invent data or show fake progress. Use realistic sample investigation data and include loading, empty, error, and populated states.
>
> The result should be restrained, credible, technically precise, accessible, and suitable for extended daily use by an analyst. Use a consistent design system and reusable components rather than designing each screen independently.

---

## 12. API Design

Keep the public API small and stable. The frontend should not call individual intelligence modules directly.

Initial endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/investigations` | Create and start investigation |
| GET | `/api/v1/investigations` | List investigations |
| GET | `/api/v1/investigations/{id}` | Retrieve investigation |
| GET | `/api/v1/investigations/{id}/results` | Retrieve results |
| GET | `/api/v1/investigations/{id}/events` | Retrieve execution events |
| POST | `/api/v1/investigations/{id}/cancel` | Cancel investigation |
| POST | `/api/v1/investigations/{id}/refresh` | Refresh selected/expired results |
| GET | `/api/v1/modules` | List available modules |
| GET | `/api/v1/health` | Application health |

Use server-sent events (SSE) for live progress in the MVP if needed. Keep the initial implementation simple; do not add a message broker until workload and deployment requirements justify it.

### Example create request

```json
{
  "input_type": "email",
  "value": "analyst@example.com",
  "mode": "standard",
  "modules": []
}
```

The backend must validate the request and apply the user's permissions and module availability. An empty module list means use the planner's safe default set for that input type.

---

## 13. Development Roadmap

Build in vertical slices: each phase should produce a testable working result.

### Phase 0 — Product and engineering setup

**Deliverables**
- Confirm MVP scope and prohibited capabilities.
- Create repository and project structure.
- Define environment configuration and secrets handling.
- Establish code formatting, linting, and test commands.
- Write architecture and module-interface documentation.

**Exit criteria:** A clean repository starts locally and automated checks run.

### Phase 1 — Backend foundation

**Deliverables**
- FastAPI application and versioned routes.
- Pydantic request/response schemas.
- Investigation and module-run models.
- Module interface and registry.
- Orchestrator planner and runner.
- Shared HTTP client lifecycle.
- Structured logging and error handling.

**Exit criteria:** A mocked module can be selected, executed, and returned through the API.

### Phase 2 — Persistence and execution controls

**Deliverables**
- SQLite schema and migrations.
- Investigation repositories.
- Module execution history.
- Global and per-source concurrency controls.
- Timeouts, bounded retries, and cancellation.
- Cache interface and TTL support.

**Exit criteria:** Investigations survive application restarts and duplicate work is reduced safely.

### Phase 3 — First intelligence modules

Implement one input type at a time.

1. Domain: DNS, MX, SPF, DMARC.
2. Email: public Gravatar, GitHub, and PGP associations.
3. Username: selected public profile sources.
4. Phone: numbering-plan parsing and metadata.
5. Image: safe metadata and duplicate detection.

**Exit criteria:** Every module passes isolated tests and returns the common result schema.

### Phase 4 — Evidence and intelligence processing

**Deliverables**
- Evidence storage and provenance.
- Entity normalization.
- Deduplication.
- Relationship management.
- Confidence scoring with rationale.
- Conflict handling.
- JSON report export.

**Exit criteria:** Results from multiple modules can be merged without losing source attribution.

### Phase 5 — Frontend foundation and design system

**Deliverables**
- App shell and navigation.
- Typography, color, spacing, and component tokens.
- Reusable buttons, inputs, tables, tabs, dialogs, badges, and notifications.
- Responsive layout and accessibility baseline.
- Overview and investigation list screens.

**Exit criteria:** The frontend has a consistent, usable design system and connects to the backend health endpoint.

### Phase 6 — Investigation experience

**Deliverables**
- New investigation workflow.
- Input validation and type-specific options.
- Execution progress and module statuses.
- Findings and evidence views.
- Entity relationship view.
- Filters and source detail panel.
- Cancellation and partial-result handling.

**Exit criteria:** A user can complete an investigation from the UI and inspect the supporting evidence.

### Phase 7 — Reports and hardening

**Deliverables**
- JSON export and human-readable report.
- Authentication and authorization.
- Retention and deletion controls.
- API input validation and upload limits.
- Dependency and license review.
- Integration tests and failure simulations.
- Performance and resource profiling.
- Deployment instructions.

**Exit criteria:** The MVP meets its functional, security, reliability, and documentation requirements.

---

## 14. Testing Strategy

### Unit tests

- Input normalization and validation.
- Module selection and registry behavior.
- Evidence schema validation.
- Confidence calculation.
- Deduplication and entity linking.
- Cache key and expiry behavior.
- Phone parsing and image metadata validation.

### Integration tests

- API request through orchestrator to mocked modules.
- Multiple modules completing independently.
- Partial success when one module fails.
- Rate-limit and timeout handling.
- Investigation persistence and retrieval.
- Cancellation behavior.
- Report generation.

### Frontend tests

- Form validation.
- Module selection.
- Loading and partial-result states.
- Error and empty states.
- Table filtering and sorting.
- Evidence detail navigation.
- Keyboard navigation and responsive layout.

### Performance checks

Measure rather than guess:

- Time to first result.
- Total investigation duration.
- Peak memory per investigation.
- Concurrent investigation behavior.
- Cache hit rate.
- Number of outbound requests per investigation.

Do not optimize prematurely. Establish a baseline with mocked modules, then profile real integrations.

---

## 15. Security, Privacy, and Operational Requirements

- Require authentication before storing or viewing private investigation history.
- Enforce authorization at the API and repository layers.
- Validate and size-limit all inputs and image uploads.
- Treat external source content as untrusted data.
- Prevent server-side request forgery: modules must not fetch arbitrary user-supplied URLs without strict allowlisting and network controls.
- Keep secrets out of source code, frontend bundles, logs, and reports.
- Apply per-user and per-source request limits.
- Record security-relevant audit events without logging unnecessary personal data.
- Use secure transport in deployed environments.
- Define data retention and deletion behavior before public deployment.
- Respect provider terms, API policies, applicable laws, and authorization boundaries.
- Make the purpose and limitations of each module visible to the operator.

---

## 16. MVP Definition of Done

The MVP is ready for controlled use when all of the following are true:

- [ ] The frontend communicates only with the application API.
- [ ] The API routes investigation requests through one orchestrator.
- [ ] The orchestrator selects only relevant modules.
- [ ] All modules implement the common interface and result schema.
- [ ] Module failures do not terminate unrelated work.
- [ ] Shared resource limits and cancellation work.
- [ ] Evidence retains source, timestamp, and verification state.
- [ ] Aggregation preserves conflicts and source attribution.
- [ ] Confidence scores include an explainable rationale.
- [ ] Investigations and results persist in SQLite.
- [ ] All five input categories have a defined, tested module path.
- [ ] The UI supports loading, empty, partial, error, and completed states.
- [ ] Reports can be exported.
- [ ] Authentication, authorization, retention, and deletion controls are implemented before multi-user deployment.
- [ ] Documentation explains setup, module development, API usage, and limitations.

---

## 17. Immediate Next Actions

Work through these in order. Do not begin by building all five intelligence categories simultaneously.

1. Create the monorepo and initial frontend/backend applications.
2. Define the Pydantic schemas and module interface.
3. Implement the module registry and investigation planner.
4. Implement the orchestrator with one mocked email module.
5. Add SQLite persistence and module-run status tracking.
6. Build the first complete vertical slice: create investigation → execute module → store evidence → show result in UI.
7. Add real public-source modules one at a time.
8. Expand to domain, username, phone, and image workflows.

**Recommended first milestone:** A working application where a user submits an email, the backend router selects a mocked resolver, the resolver returns standardized evidence, SQLite stores the result, and the frontend displays it in the investigation workspace.

That milestone validates the architecture before time is invested in external integrations or visual polish.
