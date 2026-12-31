# Email Intelligence Module — Development Plan

**Parent project:** Automated OSINT Platform  
**Document type:** Module-level engineering development plan  
**Status:** Proposed  
**Version:** 1.0  
**Parent specification:** `plan.md`  
**Implementation location:** `apps/api/app/modules/email/`

---

## 1. Purpose

The Email Intelligence Module is one input-specific module within the Automated OSINT Platform. Its responsibility is to collect and structure publicly available, authorized intelligence directly associated with a submitted email address.

It must integrate with the platform's shared Investigation Orchestrator, module registry, execution context, evidence services, storage layer, and reporting pipeline.

This document defines the email module's responsibilities and implementation sequence. It does **not** define a separate backend, API server, execution runner, database, or frontend. Those are platform-level services defined in `plan.md`.

### Primary objective

Given a validated email address, identify relevant public evidence such as:

- Public profile information explicitly associated with the address.
- Public usernames and display names associated with the address.
- Publicly visible identity records, such as PGP user IDs.
- Public repository or commit references that expose the address.
- Public avatar or profile references where available.
- Source and verification metadata for every finding.

The module must distinguish direct observations from inferred associations. It must not claim that an email address belongs to a particular person solely because a username, display name, or avatar looks similar.

---

## 2. Scope and Boundaries

### 2.1 In scope

- Email syntax validation and normalization, using the platform's shared validation conventions.
- Public Gravatar profile lookup where supported.
- Public GitHub commit/email association lookup through supported interfaces.
- Public OpenPGP identity lookup through available keyserver interfaces.
- Optional integration with legitimate breach-exposure metadata providers, using authorized access and provider terms.
- Evidence extraction, normalization, provenance, and confidence inputs.
- Returning discovered public usernames and profile references to the platform for optional downstream username investigation.
- Clear module statuses for no results, rate limits, unavailable providers, timeouts, and errors.

### 2.2 Out of scope

- Third-party account registration or account-existence checks.
- Private or masked account-recovery email/phone extraction.
- Access to private accounts, private datasets, or non-public records.
- Undocumented mobile endpoints.
- CAPTCHA, authentication, access-control, or rate-limit bypass.
- Scraping that violates provider terms or access restrictions.
- Inferring a person's identity from an email prefix alone.
- Treating a breach record as proof that a current account or identity is valid.
- Performing domain reconnaissance internally when the platform's Domain Intelligence Module owns that responsibility.

The module must only use public information and authorized provider interfaces for legitimate investigation purposes.

---

## 3. Integration with the Parent Platform

### 3.1 Ownership boundaries

| Responsibility | Owning component |
|---|---|
| HTTP API and request validation | Platform API |
| Investigation creation and lifecycle | Investigation Orchestrator |
| Module selection and execution | Planner and Runner |
| Shared HTTP client and concurrency | Execution Context / Runner |
| Email-specific collection | Email Intelligence Module |
| Domain DNS, MX, SPF, DMARC | Domain Intelligence Module |
| Username follow-up investigation | Username Intelligence Module |
| Evidence persistence | Shared Evidence and Storage Services |
| Cross-module deduplication | Shared Aggregation / Deduplication Services |
| Cross-module confidence policy | Shared Confidence Service |
| Report generation and export | Platform Reporting Services |
| Frontend and progress display | Web Application |

The Email Module must not create its own FastAPI routes, database connection, global HTTP client, cache implementation, rate limiter, or independent investigation runner.

### 3.2 Email investigation flow

```text
Frontend
   |
   v
Platform API
   |
   v
Investigation Orchestrator
   |
   +---- Validate and normalize email
   |
   +---- Build execution plan
   |
   +---- Email Intelligence Module
   |        |
   |        +---- Gravatar resolver
   |        +---- GitHub public association resolver
   |        +---- PGP identity resolver
   |        +---- Optional breach metadata adapter
   |
   +---- Domain Intelligence Module
   |        |
   |        +---- DNS / MX / SPF / DMARC
   |
   v
Shared Evidence Aggregation
   |
   +---- Normalize and deduplicate
   +---- Preserve source provenance
   +---- Calculate confidence
   +---- Store evidence and relationships
   |
   v
Optional downstream username investigation
   |
   v
Investigation results and report
```

The orchestrator decides whether domain and username modules should run. The Email Module returns evidence and candidate entities; it does not directly invoke other modules.

### 3.3 Cross-module handoff

When an email resolver discovers a username, the Email Module should return it as evidence with its source and association type. The platform planner may then offer or schedule a Username Intelligence Module run according to the investigation mode and user-selected options.

Do not call the Username Module directly from an email resolver. This keeps module dependencies one-directional and leaves execution policy with the orchestrator.

---

## 4. Module Directory Structure

Use the parent platform's repository structure. The email-specific directory should remain small and focused.

```text
apps/api/app/modules/email/
├── __init__.py
├── module.py                 # Email module entry point / adapter
├── normalizer.py             # Email-specific normalization helpers
├── resolvers/
│   ├── __init__.py
│   ├── gravatar.py
│   ├── github_public.py
│   └── pgp.py
├── providers/
│   ├── __init__.py
│   └── breach_metadata.py    # Optional authorized provider adapter
├── mappers/
│   ├── __init__.py
│   └── evidence_mapper.py    # Convert provider responses to Evidence
└── tests/
    ├── test_normalizer.py
    ├── test_gravatar.py
    ├── test_github_public.py
    ├── test_pgp.py
    ├── test_evidence_mapper.py
    └── test_email_module.py
```

Shared models, HTTP transport, logging, configuration, caching, rate limiting, storage, aggregation, and confidence logic remain in the platform-level locations defined in `plan.md`.

---

## 5. Module Contract

The email module must implement the common `IntelligenceModule` interface defined in the parent plan.

### 5.1 Input

The orchestrator supplies a `ModuleInput` through the module interface:

```python
class ModuleInput(BaseModel):
    investigation_id: str
    input_type: str
    value: str
    options: dict[str, Any] = {}
```

Expected values:

- `input_type`: `email`
- `value`: submitted email address
- `options`: module selections and safe execution preferences approved by the platform planner

The module must not assume that frontend input is trustworthy. Validate the normalized value again at the module boundary.

### 5.2 Execution context

The module receives the platform's shared `ExecutionContext`. It should use the services provided there, including:

- Shared asynchronous HTTP transport.
- Application configuration.
- Structured logger.
- Cache interface.
- Per-source rate-limit interface.
- Cancellation state.
- Module-specific execution settings.

Do not instantiate a new unmanaged `httpx.AsyncClient` inside each resolver. Do not store investigation-specific state in module-level globals.

### 5.3 Output

Return the parent platform's `ModuleResult` schema:

```python
class ModuleResult(BaseModel):
    module: str
    status: str
    evidence: list[Evidence] = []
    summary: str | None = None
    duration_ms: int = 0
    error_code: str | None = None
```

Each evidence item must use the shared platform `Evidence` model:

```python
class Evidence(BaseModel):
    value: str
    evidence_type: str
    source: str
    source_url: str | None = None
    observed_at: datetime
    confidence: float
    verification_status: str
    metadata: dict = {}
```

Use the exact field names and status vocabulary from `plan.md`. Do not introduce a second `EmailProfile`, `ModuleResult`, or incompatible evidence schema.

### 5.4 Status handling

Use the shared status values:

- `completed`
- `no_results`
- `skipped`
- `rate_limited`
- `timeout`
- `unavailable`
- `failed`

A resolver returning no public match is not an execution failure. A provider timeout must not erase successful evidence returned by other resolvers.

---

## 6. Email Processing Pipeline

### Step 1 — Validate and normalize

Responsibilities:

1. Trim surrounding whitespace.
2. Validate email syntax using a maintained validation approach.
3. Normalize the domain to lowercase and IDNA form where applicable.
4. Preserve the original submitted value for display only where required.
5. Produce a normalized value for lookups and cache keys.
6. Extract the domain for the platform planner to schedule domain intelligence separately.

Do not assume that every email local part is case-insensitive. Apply conservative normalization and preserve the original value.

Do not use local-part splitting to present guessed usernames as discoveries. If a future feature generates candidate search terms, label them as unverified suggestions and keep them separate from evidence.

### Step 2 — Build the resolver execution plan

The Email Module exposes resolver metadata to the platform registry. The planner selects enabled resolvers according to the investigation mode and available configuration.

Initial resolver set:

| Resolver | Input | Purpose |
|---|---|---|
| Gravatar | Normalized email | Retrieve an available public profile association |
| GitHub public | Normalized email | Find public commit or repository evidence associating the address |
| PGP | Normalized email | Find public OpenPGP identity records |
| Breach metadata | Normalized email | Optional authorized provider metadata lookup |

Resolvers must not be executed when disabled, unconfigured, disallowed by provider policy, or unnecessary for the selected execution mode.

### Step 3 — Execute independently

- Run eligible resolvers asynchronously.
- Use the shared HTTP client and execution context.
- Apply per-source concurrency and timeout settings.
- Respect provider rate limits and documented API policies.
- Use bounded retries only for retryable failures.
- Support cancellation.
- Return a separate result for each resolver.
- Preserve partial success when another resolver fails.

### Step 4 — Map provider responses to evidence

Each resolver should return provider-specific data to an evidence mapper. The mapper converts observations into the common `Evidence` schema.

Evidence examples:

| Evidence type | Example observation |
|---|---|
| `public_profile` | A public profile endpoint explicitly associates the email |
| `public_username_association` | A public repository record associates an author username with the email |
| `pgp_identity` | A public PGP user ID contains the email |
| `public_avatar_reference` | A public profile exposes an avatar URL |
| `breach_metadata` | An authorized provider reports an exposure category |

Every item should include:

- Source identifier.
- Source URL or provider reference when available.
- Observation timestamp.
- Verification status.
- Initial evidence confidence.
- Relevant provider metadata.

Do not copy unnecessary personal or breach data into the evidence record. Store only fields required for the investigation and allowed by the provider's terms.

### Step 5 — Return results to the platform

The Email Module returns its `ModuleResult` to the orchestrator. Shared platform services then handle:

- Cross-module normalization.
- Deduplication.
- Evidence persistence.
- Relationship creation.
- Confidence scoring.
- Report generation.

The module may provide an initial source-quality assessment, but the platform Confidence Service owns the final cross-source confidence policy.

---

## 7. Resolver Specifications

### 7.1 Gravatar resolver

**Objective:** Retrieve publicly available profile information when an email hash resolves to a public profile.

**Implementation tasks:**

1. Normalize the email according to the provider's documented requirements.
2. Generate the required compatibility hash locally.
3. Query the supported public profile interface.
4. Validate the response structure.
5. Extract only fields exposed publicly and relevant to the investigation.
6. Map fields to evidence records.
7. Record the provider URL and observation time.
8. Return `no_results` when no public profile is available.

**Potential outputs:**

- Public username.
- Display name.
- Public profile URL.
- Public avatar reference.
- Publicly linked accounts, if exposed by the supported interface.

**Important:** A hash is not anonymization. Do not treat an email hash as private or irreversible.

**Tests:**

- Valid public profile response.
- No profile found.
- Malformed provider response.
- HTTP 429.
- Provider timeout.
- Unexpected server response.

### 7.2 GitHub public association resolver

**Objective:** Collect public repository or commit evidence that explicitly associates an email address with a public author identity.

**Implementation tasks:**

1. Use supported GitHub APIs or documented public interfaces.
2. Apply configured API credentials where required.
3. Respect documented rate limits and search limitations.
4. Extract public repository and commit references.
5. Record author association evidence without assuming account ownership.
6. Avoid collecting unrelated commit content or unnecessary personal information.
7. Preserve the exact source URL and observation time.

**Potential outputs:**

- Public author username.
- Repository URL.
- Commit URL.
- Public author display name where present.
- Commit timestamp.
- Association type and provider metadata.

**Limitations:**

- Public search may be incomplete.
- Commit author metadata can be user-supplied and may not prove account ownership.
- A commit email may be outdated, shared, or configured incorrectly.
- Missing results do not establish that an address has no public presence.

**Tests:**

- Known public association fixture.
- No matching public records.
- Duplicate records.
- Rate-limited response.
- Invalid or incomplete author metadata.
- Timeout and server failure.

### 7.3 PGP identity resolver

**Objective:** Find public OpenPGP records containing an email identity.

**Implementation tasks:**

1. Query supported public keyserver interfaces.
2. Validate returned key and user-ID data.
3. Extract only public identity fields relevant to the investigation.
4. Record keyserver source and public record URL where available.
5. Preserve key creation metadata where exposed.
6. Treat each user ID as a public record association, not proof of current identity.

**Potential outputs:**

- Public PGP user ID.
- Associated public email identity.
- Public key fingerprint.
- Key creation metadata.
- Keyserver reference.

**Tests:**

- Public matching key fixture.
- No matching key.
- Multiple matching records.
- Malformed keyserver response.
- Rate limit and timeout.

### 7.4 Optional breach metadata adapter

**Objective:** Retrieve limited exposure metadata from a legitimate provider when the project has authorized access.

**Requirements:**

- Provider must be explicitly configured.
- API credentials must be stored through platform configuration, not source code.
- Follow provider terms, permitted use, and rate limits.
- Return exposure categories and source references where allowed.
- Avoid downloading, displaying, or retaining raw leaked credentials, passwords, session tokens, or unrelated personal records.
- Return `skipped` when no provider is configured.
- Distinguish provider-reported exposure from independently verified facts.

**Potential outputs:**

- Provider name.
- Reported exposure date or period, if available.
- Data categories exposed.
- Provider record reference.
- Retrieval timestamp.

Do not implement infostealer-log collection or credential retrieval in this module.

---

## 8. Resource and Reliability Requirements

The Email Module must follow the platform-wide resource policy in `plan.md`.

### Required behavior

- Reuse the shared HTTP client.
- Use asynchronous I/O for network operations.
- Apply per-resolver timeouts.
- Respect source-specific rate limits.
- Use bounded retries with exponential backoff and jitter where appropriate.
- Avoid retrying permanent errors.
- Check the shared cache before repeat requests.
- Use cache keys based on normalized email, resolver, relevant options, and resolver version.
- Use source-appropriate cache TTLs.
- Support cancellation.
- Limit response size and validate content type.
- Avoid duplicate calls to the same provider during one investigation.
- Do not run disabled or unconfigured resolvers.

### Failure isolation

A failure in one resolver must not cancel unrelated resolver tasks. The module should return partial results and accurate per-resolver execution statuses to the orchestrator.

Do not silently convert provider failures into `no_results`. Keep absence of evidence distinct from inability to collect evidence.

### Logging

Log:

- Resolver name.
- Investigation ID.
- Execution duration.
- Result status.
- HTTP status category where applicable.
- Retry count.
- Cache hit or miss.

Do not log raw email addresses, API keys, response bodies containing personal information, or sensitive provider payloads. Use an approved redacted identifier for correlation.

---

## 9. Evidence Mapping and Confidence Inputs

### 9.1 Evidence quality

The resolver should provide an initial assessment based on the directness and reliability of the observed association.

Illustrative starting guidance:

| Observation | Initial confidence guidance |
|---|---:|
| Provider profile explicitly associates the exact email | High |
| Public PGP user ID contains the exact email | High |
| Public commit metadata contains the exact email | High, subject to author-metadata limitations |
| Public profile has only a similar display name | Low |
| Email prefix resembles a username | Not a finding; do not emit as confirmed evidence |

These values are not calibrated probabilities. The shared Confidence Service must apply the platform's final policy and preserve its rationale.

### 9.2 Evidence preservation

- Keep the original source reference.
- Keep the observation timestamp.
- Preserve multiple independent sources for the same entity association.
- Do not discard conflicting observations.
- Do not increase confidence by counting duplicated observations from the same underlying source.
- Keep inferred candidates separate from observed evidence.

### 9.3 Downstream relationships

The Email Module may return evidence linking:

- Email → public username.
- Email → public profile.
- Email → public PGP identity.
- Email → public repository/commit reference.
- Email → avatar reference.

The shared Entity and Relationship Services own persistence and graph construction. The Email Module should not create its own graph database or relationship store.

---

## 10. Configuration

All resolver settings should be defined through the platform's central configuration system. The Email Module may declare its required configuration keys but must not introduce a separate configuration loader.

Example configuration shape:

```env
EMAIL_MODULE_ENABLED=true
EMAIL_GRAVATAR_ENABLED=true
EMAIL_GITHUB_ENABLED=true
EMAIL_PGP_ENABLED=true
EMAIL_BREACH_METADATA_ENABLED=false

GITHUB_TOKEN=
BREACH_PROVIDER_API_KEY=
```

The exact environment-variable names should be finalized with the platform configuration conventions.

Requirements:

- Disabled by default for optional integrations.
- No secrets committed to the repository.
- No secrets exposed to the frontend.
- Missing optional credentials result in `skipped`, not an application crash.
- Provider settings must include documented rate and timeout limits.
- Configuration changes should not require editing resolver source code.

---

## 11. Testing Plan

### 11.1 Unit tests

- Email normalization and validation.
- Provider response parsing.
- Evidence mapping.
- Verification-status mapping.
- Resolver status mapping.
- Cache-key generation.
- Redaction of sensitive log fields.

### 11.2 Integration tests

Use mocked provider responses for predictable, repeatable tests.

- Email investigation invokes only eligible email resolvers.
- Domain intelligence is scheduled by the orchestrator, not called directly by the Email Module.
- Resolver results conform to the shared `ModuleResult` schema.
- One resolver failure does not discard other resolver results.
- Cache prevents unnecessary repeated provider requests.
- Rate limits and timeouts are represented accurately.
- Cancellation stops eligible outstanding work.
- Optional breach adapter returns `skipped` when unconfigured.
- Evidence is persisted by shared platform services.

### 11.3 Test fixtures

Maintain fixtures for:

- Valid public profile.
- Empty/no-match response.
- Multiple public associations.
- Malformed response.
- HTTP 429.
- HTTP 5xx.
- Timeout.
- Invalid JSON.
- Unexpected response size or content type.

Tests must not depend on live third-party services for their normal pass/fail result.

---

## 12. Implementation Roadmap

Implement the Email Module as a vertical slice within the platform roadmap. The phases below are module-specific and do not replace the parent platform's phases.

### Email Phase E0 — Module contract and skeleton

**Tasks**
- Create the email module directory.
- Implement the module entry point.
- Import shared platform models and `ExecutionContext`.
- Register the email module through the shared registry.
- Implement input validation.
- Add a mocked resolver.

**Deliverable:** The orchestrator can discover and execute the Email Module and receive a valid `ModuleResult`.

**Exit criteria:** Module contract and registry tests pass.

### Email Phase E1 — First public resolver

**Tasks**
- Implement the Gravatar resolver.
- Add provider response validation.
- Map results to shared evidence.
- Add cache and error handling through shared services.
- Add mocked unit tests.

**Deliverable:** A working public profile resolver.

**Exit criteria:** Positive, empty, malformed, timeout, and rate-limited cases pass.

### Email Phase E2 — Additional public resolvers

**Tasks**
- Implement GitHub public association resolver.
- Implement PGP identity resolver.
- Add resolver-specific configuration.
- Add source attribution and test fixtures.
- Verify partial success behavior.

**Deliverable:** Three independent public resolvers integrated with the common module contract.

**Exit criteria:** Resolver failures remain isolated and all results preserve provenance.

### Email Phase E3 — Optional provider integration

**Tasks**
- Define the authorized breach metadata provider interface.
- Implement configuration and credential handling.
- Add minimal exposure-category mapping.
- Add `skipped` behavior when unconfigured.
- Test provider errors and data minimization.

**Deliverable:** Optional breach metadata integration.

**Exit criteria:** No raw credentials or unnecessary leaked personal data are collected or retained.

### Email Phase E4 — Aggregation and downstream handoff

**Tasks**
- Verify evidence mapping against shared schemas.
- Test deduplication through platform services.
- Return username/profile entities for optional downstream investigation.
- Verify domain handoff through the orchestrator.
- Validate report output.

**Deliverable:** Email findings appear correctly in the unified investigation result.

**Exit criteria:** Evidence remains traceable from the final report back to its originating resolver and source.

### Email Phase E5 — Hardening and completion

**Tasks**
- Run full unit and integration suite.
- Review provider policies and API limits.
- Profile execution time and outbound request count.
- Review logging for personal-data leakage.
- Update module documentation.
- Verify behavior under partial failure and cancellation.

**Deliverable:** Stable Email Module ready for controlled MVP use.

---

## 13. Acceptance Criteria

The Email Module is complete when:

- [ ] It is registered with the shared platform module registry.
- [ ] It implements the parent `IntelligenceModule` contract.
- [ ] It uses the parent `ModuleInput`, `Evidence`, and `ModuleResult` schemas.
- [ ] It does not create its own API, runner, database, cache, or rate limiter.
- [ ] It validates and normalizes email input.
- [ ] It supports Gravatar, GitHub public association, and PGP resolvers.
- [ ] Optional breach integration is disabled unless authorized and configured.
- [ ] Every finding has source attribution and an observation timestamp.
- [ ] Observed facts are distinguished from inferred associations.
- [ ] Resolver errors are isolated and accurately reported.
- [ ] Shared resource limits, cancellation, and caching are respected.
- [ ] Domain checks are delegated to the Domain Intelligence Module.
- [ ] Username follow-up is delegated to the orchestrator.
- [ ] Evidence is persisted and deduplicated by shared platform services.
- [ ] Tests use mocked external responses.
- [ ] No private recovery information or unauthorized account enumeration is performed.

---

## 14. First Development Milestone

The first milestone should validate integration, not maximize the number of data sources.

Build this end-to-end path:

```text
User submits email
        |
        v
Platform API validates request
        |
        v
Orchestrator selects Email Module
        |
        v
Email Module normalizes input
        |
        v
Mock Gravatar resolver executes
        |
        v
Resolver maps response to shared Evidence
        |
        v
Email Module returns ModuleResult
        |
        v
Shared services store and aggregate evidence
        |
        v
Frontend displays source-backed result
```

### Milestone completion checklist

- [ ] Email Module is discovered by the registry.
- [ ] Orchestrator selects it for `input_type=email`.
- [ ] Mock resolver receives the shared execution context.
- [ ] Resolver returns the shared evidence schema.
- [ ] Module result is persisted through platform storage.
- [ ] Frontend displays the result and its source.
- [ ] A mocked resolver failure produces a visible module status without crashing the investigation.

**Do not implement all resolvers before this first milestone works.** Once the integration path is proven, add Gravatar, GitHub, and PGP one at a time.

---

## 15. Relationship to `plan.md`

`plan.md` is the authoritative specification for the overall Automated OSINT Platform. This document is the detailed implementation plan for the Email Intelligence Module only.

If a shared concern changes, update `plan.md` first and then align this document. The following platform contracts must remain consistent:

- Repository location: `apps/api/app/modules/email/`
- Backend: Python 3.11+ with FastAPI at the application boundary.
- Module execution: shared Investigation Orchestrator and Runner.
- Module interface: shared `IntelligenceModule` protocol.
- Input schema: shared `ModuleInput`.
- Output schema: shared `Evidence` and `ModuleResult`.
- Execution context: shared HTTP transport, configuration, logger, cache, rate limits, and cancellation.
- Persistence: shared SQLite storage and repositories.
- Aggregation: shared evidence, deduplication, relationship, and confidence services.
- Reporting: shared platform reporting services.
- Frontend integration: through the platform API only.

The Email Module must remain independently testable, but it must not become an independent application inside the application.
