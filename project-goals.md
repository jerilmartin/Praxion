# Praxion: Autonomous Cloud Infrastructure Security, Agent Governance and Remediation

## Project Goals & Progress

> **Update policy**: This file must be updated after every significant code change.
> Record what was done, what objective it satisfies, and what remains.

---

## Project Overview

**Domain:** Agentic AI, cloud infrastructure security, machine learning and DevSecOps.

**Praxion** is a local-first, AI-powered platform that uses coordinated agents to investigate
cloud infrastructure security risks, assess their impact and propose or carry out controlled
remediation. It combines infrastructure security with governance of the agents that perform
security operations, so their actions are authorized, observable, explainable and accountable.

### Updated Project Goal

Develop a security-governed platform that demonstrates how AI agents can investigate and respond
to cloud infrastructure security issues without receiving unrestricted control over the
infrastructure they manage. The project addresses two linked questions:

1. How can AI agents autonomously investigate and respond to infrastructure security issues?
2. How can the system prevent unauthorized agent actions and detect unexpected or potentially
   unsafe agent behaviour?

The LLM may propose an action, but an external deterministic authorization layer decides whether
the action is permitted. High-impact changes require human approval, are executed through a
controlled layer, and are verified and recorded.

### Project Description

Praxion works against a simulated cloud environment containing resources such as virtual
machines, storage services, networks and IAM policies. Checkov and Trivy identify vulnerabilities
and misconfigurations. Specialized agents investigate findings, use a NetworkX dependency graph
to assess relationships and possible attack paths, and develop remediation plans.

Open Policy Agent (OPA) evaluates sensitive tool calls against policy before execution. Machine
learning based behavioural monitoring (Isolation Forest) identifies unusual activity and can raise
alerts or trigger additional safeguards; it does not grant or revoke permissions. For high-impact
remediation, the system requests human approval, executes approved changes through a controlled
layer, verifies the outcome and records an audit trail. A centralized dashboard is intended to
show infrastructure risks, agent decisions, authorization outcomes, anomalies and remediation
history.

### Research Focus and Contribution

The central contribution is the integration of infrastructure security automation with security
governance of the agents performing it. The project does not claim to invent vulnerability
scanning, attack-path analysis, AI remediation or anomaly detection individually. Its contribution
is an engineering and research demonstration of how these capabilities can work together under
external authorization, behavioural monitoring, adversarial evaluation and accountable remediation.

The work is organized around three pillars:

1. **Intelligent infrastructure security:** discovery, scanning, dependency graphs, risk
   investigation and remediation planning.
2. **AI agent security and governance:** least-privilege tool access, OPA authorization,
   behavioural anomaly detection and adversarial agent testing.
3. **Controlled autonomous remediation:** human approval, safe execution, post-change
   verification and auditability.

Graph analysis provides resource relationships and potential impact; it is not itself AI. OPA
enforces individual operation permissions, while behavioural monitoring looks for patterns across
agent activity. These controls complement each other, and the ML model never replaces OPA's
authorization decision.

---

## Objectives Tracker

| ID | Objective | Status | Notes |
|----|-----------|--------|-------|
| OBJ-1 | Simulated cloud infrastructure environment | 🟡 Skeleton | `infrastructure/terraform/simulated/main.tf` created with intentional misconfigs |
| OBJ-2 | Specialized AI agents (discovery, scan, remediation) | 🟡 Skeleton | Agent classes stubbed; `NotImplementedError` on all methods |
| OBJ-3 | Infrastructure dependency graph + attack paths | 🟡 Skeleton | `InfrastructureGraph` class built with NetworkX; pending DB integration |
| OBJ-4 | Agent identity, least-privilege permissions + OPA authorization | 🟡 Skeleton | `GovernanceAgent` + `OPAPolicyClient` stubbed; Rego policy written; authorization is the deterministic enforcement layer |
| OBJ-5 | Adversarial agent testing + ML behavioural anomaly detection | 🟡 Skeleton | `AttackSimulator` + `AnomalyDetectionAgent` stubbed; training script ready; ML flags unusual patterns but does not authorize actions |
| OBJ-6 | Centralized observability / dashboard | 🟡 Skeleton | OpenTelemetry helpers stubbed; frontend pages not yet created |
| OBJ-7 | Controlled remediation with human approval, execution verification and auditability | 🟡 Skeleton | Approval + Remediation models and endpoints stubbed |

---

## Functional Requirements Tracker

| ID | Requirement | Status |
|----|-------------|--------|
| FR-01 | Discover and maintain resource inventory | 🔵 Discovery agent, repository upsert, infrastructure schemas, and REST API endpoints implemented |
| FR-02 | Scan configurations and identify findings | 🟡 Endpoint + scanner wrappers stubbed |
| FR-03 | Represent resource relationships and attack paths | 🟡 Graph module built; endpoint returns 501 |
| FR-04 | Register agents and assign roles/permissions | 🟡 Model + endpoint stubbed |
| FR-05 | Evaluate operations against authorization policies | 🟡 OPA client + Rego policy written; wired to governance agent |
| FR-06 | Simulate agent attacks and record outcomes | 🟡 Simulator + endpoint stubbed; 4 scenarios defined |
| FR-07 | ML-based anomaly detection | 🟡 Agent stubbed; training script complete |
| FR-08 | Human approval/rejection workflow | 🟡 Model + endpoints stubbed |
| FR-09 | Activity logs and execution results | 🟡 Model + endpoint stubbed; OTEL helpers ready |
| FR-10 | Detect and record adversarial attempts against agents (including unauthorized access, privilege escalation, prompt injection, excessive tool use and cross-agent misuse) | 🟡 Simulator + endpoint stubbed; 4 scenarios defined |
| FR-11 | Require approval for sensitive remediation, execute approved changes through a controlled layer, and verify outcomes | 🟡 Approval + Remediation models and endpoints stubbed |
| FR-12 | Evaluate end-to-end effectiveness: blocked unauthorized actions, detected anomalies, graph-based impact assessment, approval enforcement and successful remediation verification | 🔴 Evaluation criteria defined; measurement and experiments pending |

---

## Changelog

### 2026-12-09 — Supabase PostgreSQL Environment & `asyncpg` Pooler Support

**What was done:**
- Updated `.env.example` (and created `.env`) with Supabase PostgreSQL connection templates (`DATABASE_URL` and `SYNC_DATABASE_URL`).
- Updated `backend/app/db/session.py` (`_prepare_async_db_args`) to normalize `sslmode=require` into `asyncpg`'s `ssl="require"`, strip `pgbouncer=true`, and set `statement_cache_size=0` for Supabase pooler connections.
- Added unit tests in `tests/unit/test_db_session.py` verifying Supabase URL parsing and engine creation.

### 2026-12-06 — Sprint 1 Presentation Dashboard & Live Findings/Graph/Agents APIs

**What was done:**
- Wired `/api/v1/findings/` (`GET /`, `POST /scan`, `GET /{finding_id}`) with Checkov/Trivy scanning and deterministic baseline IaC checks when external CLI binaries are absent.
- Wired `/api/v1/graph/` (`GET /`, `GET /attack-paths`) using `InfrastructureGraph` (NetworkX) to compute topology edges, centrality, and entry-to-sensitive attack paths.
- Wired `/api/v1/agents/` and `/api/v1/logs/` to expose registered agents (seeding default discovery/security/remediation agents if empty) and activity logs.
- Upgraded `frontend/src/pages/Dashboard.jsx` into a 4-tab Sprint 1 console: Infrastructure Inventory (filters, JSON inspector, `state_json` upload), Security Findings, Interactive SVG Dependency & Attack Path Graph, and Agent Governance & Activity Logs.

### 2026-12-06 — Local Development DB Fallback

**What was done:**
- Updated `backend/app/db/session.py` and `backend/app/core/application.py` with `init_database()` so that in `development` mode, if PostgreSQL is not running on port `5432`, the backend logs a warning and automatically falls back to `sqlite+aiosqlite:///./praxion_local.db`.
- Updated `backend/app/core/config.py` to check both `.env` and `../.env` when starting `uvicorn` from `backend/`.
- Added `*.db` and `*.sqlite3` to `.gitignore`.

### 2026-12-06 — React + Vite Frontend Scaffold

**What was done:**
- Scaffolded React 18 + Vite frontend in `frontend/` (`package.json`, `index.html`, `vite.config.js`, `src/App.jsx`, `src/main.jsx`, `src/index.css`, `src/services/api.js`, `src/pages/Dashboard.jsx`).
- Configured Vite dev server on port `3000` with `/api` and `/health` proxies to `http://localhost:8000` and built a starter dashboard displaying backend health and simulated infrastructure inventory.

### 2026-12-06 — Comprehensive Scanner Test Suite (`SCRUM-20`)

**What was done:**
- Added `tests/unit/test_scanner.py` covering Checkov and Trivy normalizers for empty payloads, malformed items, single/multi-finding outputs, and unknown severity fallbacks.
- Added offline mocked subprocess tests for missing binaries, `OSError`, empty stdout, malformed JSON, unexpected JSON root types, exit codes `0`/`1`/`2`, and process `TimeoutError` (verifying `proc.kill()` + `proc.wait()`).
- Added offline `SecurityScanAgent.run()` / `scan_all()` / `run_checkov()` / `run_trivy()` integration test verifying concurrent execution and `InfrastructureResource` foreign-key linking.

**Objectives satisfied:** Guarantees offline resilience and >85% test coverage across `modules/scanning/scanner.py` and `agents/security/security_agent.py` (`SCRUM-20`).

### 2026-12-06 — Core Pydantic v2 Data Contract Schemas (`SCRUM-9`)

**What was done:**
- Implemented Pydantic v2 security finding schemas in `backend/app/schemas/finding.py` (`SeverityEnum`, `FindingStatusEnum`, `ScannerTypeEnum`, `SecurityFindingBase`, `SecurityFindingCreate`, `SecurityFindingRead`) with CVE/CWE pattern validation, risk score bounds (`0.0`–`100.0`), and remediation metadata.
- Implemented Pydantic v2 agent schemas in `backend/app/schemas/agent.py` (`AgentStatusEnum`, `AgentRunStateEnum`, `AgentBase`, `AgentCreate`, `AgentRead`) with run state, status flags, and execution context.
- Exported all infrastructure, finding, agent, and common schemas from `backend/app/schemas/__init__.py`.
- Added validation, serialization, deserialization, and malformed-input unit tests in `tests/unit/test_schemas.py`.

**Objectives satisfied:** Establishes strict Pydantic v2 data contracts for `FR-01`, `FR-02`, and `FR-04` (`SCRUM-9`).

### 2026-12-06 — InfrastructureDiscoveryAgent & Repository Upsert (`SCRUM-11`)

**What was done:**
- Updated `InfrastructureDiscoveryAgent.run()` and `discover()` (`backend/agents/discovery/discovery_agent.py`) to accept direct `state_json` payloads while preserving OPA authorization gating.
- Extracted resource identifiers/ARNs, provider, resource type, configuration payload, and tags (`tags_all` / `tags`) across `values.root_module` and nested `child_modules`.
- Moved persistence to repository-level `InfrastructureResourceRepository.upsert_many()` in `backend/app/db/repository.py` so re-discovery updates existing records rather than duplicating them.
- Added Terraform state fixture `tests/fixtures/simulated_terraform_state.json` and end-to-end agent `run(state_json)` + idempotent upsert tests in `tests/unit/test_discovery_scanning.py`.

**Objectives satisfied:** Completes `OBJ-1` / `FR-01` (`SCRUM-11`) InfrastructureDiscoveryAgent implementation.

### 2026-12-06 — Discovery REST Endpoints & Infrastructure Schemas (`SCRUM-12`)

**What was done:**
- Installed missing async database and test dependencies (`asyncpg`, `aiosqlite`, `pytest-asyncio`, `python-jose`, `passlib`) to resolve `ModuleNotFoundError: No module named 'asyncpg'`.
- Added Pydantic v2 infrastructure schemas in `backend/app/schemas/infrastructure.py` (`InfrastructureResourceBase`, `InfrastructureResourceCreate`, `InfrastructureResourceRead`, `DiscoveryTriggerRequest`, `DiscoveryRunSummary`) and exported them in `backend/app/schemas/__init__.py`.
- Added `InfrastructureResourceRepository` in `backend/app/db/repository.py` with filtered queries (`resource_type`, `environment`, `is_public`), pagination (`limit`, `offset`), and idempotent `upsert_many()`.
- Updated `InfrastructureDiscoveryAgent` (`backend/agents/discovery/discovery_agent.py`) to accept optional `state_json` payloads, extract identifiers/ARNs and tags, and delegate persistence to `InfrastructureResourceRepository`.
- Implemented `/api/v1/infrastructure/` REST endpoints (`POST /discover`, `GET /`, `GET /{resource_id}`) with OpenAPI response annotations, repository-backed filtering/pagination, and DB dependency injection.
- Updated `tests/conftest.py` (in-memory `aiosqlite`, `ASGITransport`, `get_db` override) and added API integration tests in `tests/integration/test_api.py`.

**Objectives satisfied:** Completes `FR-01` / `SCRUM-12` discovery API exposure and inventory querying.

**Remaining:** Implement Pydantic schemas and REST endpoints for findings, agents, graph, governance, and remediation on their respective feature branches.

### 2026-12-04 — BaseAgent Activity-Log Reliability Review

**What was done:**
- Restored activity records for authorization denials and authorization-check errors.
- Made activity-log persistence failures non-fatal so logging cannot replace an agent result or original exception.
- Added focused BaseAgent unit cases for denied execution and activity-log failure handling.

**Objective satisfied:** Supports FR-05 authorization accountability while preserving the fail-closed execution gate.

**Verification:** All five BaseAgent unit tests pass as part of the 21-test suite.

**Remaining:** Add database transaction tests for commit/rollback behavior.

### 2026-12-04 — Terraform Discovery and IaC Scanning

**What was done:**
- Implemented Terraform resource discovery from local state and the checked-in simulated HCL configuration when no state exists.
- Normalized Terraform resource addresses, types, provider, region, configuration, tags and status into the inventory shape.
- Added database upserts for discovered infrastructure resources when a caller-owned async session is supplied.
- Implemented asynchronous Checkov and Trivy execution with timeouts, missing-binary and malformed-output errors.
- Normalized Checkov and Trivy misconfiguration results into a common finding format with severity, risk score and scanner context.
- Added finding upserts and best-effort links to discovered resources; scan-all runs the CLI tools concurrently and persists sequentially.
- Added tests for simulated HCL/state parsing, Checkov/Trivy result normalization, scanner JSON handling and idempotent resource/finding persistence.

**Objectives satisfied:** Advances OBJ-1 / FR-01 inventory discovery and OBJ-2 / FR-02 security scanning from stubs to usable local workflows. No claim is made that Terraform has been applied or scanner binaries are present in every environment.

**Verification:** Discovery/scanning tests pass; the full test suite passes with 21 tests. Ruff and Black pass for the changed Python files.

**Remaining:** Exercise the installed Checkov/Trivy CLIs against the sample Terraform configuration, resolve the Checkov/NetworkX environment conflict, and wire discovery/scanning into the orchestrator and API workflow.

### 2026-12-04 — Test Environment and Dependency Checks

**What was done:**
- Aligned the HTTPX pin with the Ollama client constraint and added SQLAlchemy asyncio support plus the SQLite async driver required by tests.
- Aligned the OpenTelemetry API/SDK/exporter and FastAPI instrumentation pins after a dependency resolution check.
- Ran the full unit, integration and simulation test suite: 21 passed.

**Remaining:** Full `requirements.txt` installation is still blocked because Checkov requires NetworkX below 2.7 while Praxion pins NetworkX 3.4.2. The test environment was installed with the other application/test dependencies; Checkov and Trivy executables were unavailable for live scanner runs.

### 2026-11-25 — BaseAgent Iteration 1

**What was done:**
- Made the shared `_execute()` contract explicit for operation and resource context.
- Kept authorization fail-closed and convert governance errors into policy denials.
- Fixed `SecurityScanAgent` initialization so it calls `BaseAgent.__init__()`.

**Remaining:** Activity-log transaction behavior and authorization-decision logging are for iteration 2.

### 2026-11-25 — BaseAgent Iteration 2

**What was done:**
- Record denied and failed authorization checks as unauthorized activity entries.
- Record allowed executions as authorized, including execution failures.
- Keep activity writes in the caller-owned transaction and prevent logging errors from changing the agent result.

**Remaining:** Verify database commit/rollback behavior with an integration test and wire callers to commit activity records.

### 2026-11-23 — Updated Project Goal and Research Focus

**What was done:**
- Reframed Praxion around the combined problem of infrastructure security and governance of the AI agents performing security operations.
- Documented the three research pillars: intelligent infrastructure security, agent security and governance, and controlled autonomous remediation.
- Clarified the distinct roles of OPA authorization, ML behavioural monitoring, graph analysis, human approval, controlled execution and post-remediation verification.
- Added functional requirements for adversarial agent testing, controlled verified remediation and measurable evaluation.

**Objective satisfied:** Aligns the project goals and requirements with the updated project description and makes the intended contribution and evaluation focus explicit.

### 2026-11-16 — Useful Additions (Session 2)

**What was done:**
- **29 `__init__.py` files** created across all Python packages — the project was unimportable without them
- **`alembic.ini`** (`backend/`) — required for `alembic upgrade head` to find the migration env
- **`pyproject.toml`** (project root) — unified config for pytest (asyncio-auto, coverage), black, ruff, mypy; replaces scattered `.cfg` files
- **`app/api/v1/endpoints/health.py`** — `GET /health` liveness probe + `GET /` root; wired into `application.py`
- **`app/core/deps.py`** — reusable FastAPI `Depends()` helpers: `DBSession`, `Pagination` (skip/limit), `CurrentUserId` (JWT decode)
- **`app/core/exceptions.py`** — domain exception hierarchy (`NotFoundError`, `ForbiddenError`, `PolicyViolationError`, `ConflictError`) + FastAPI handlers registered in app factory
- **`app/schemas/common.py`** — shared Pydantic envelopes: `PaginatedResponse[T]`, `MessageResponse`, `ErrorResponse`, `IDResponse`
- **`app/db/repository.py`** — generic async `BaseRepository[ModelT]` with `get`, `get_or_404`, `list`, `create`, `update`, `delete`
- **`agents/base_agent.py`** — abstract `BaseAgent` with built-in OPA authorization gate, timing, structured logging, and activity-log hook; `InfrastructureDiscoveryAgent` and `SecurityScanAgent` now inherit from it
- **`scripts/seed_db.py`** — runnable seed script: 1 admin user, 3 agents, 5 infra resources, 3 findings, 1 policy

**Files modified:**
- `app/core/application.py` — registers `health_router` and `register_exception_handlers`
- `agents/discovery/discovery_agent.py` — inherits `BaseAgent`
- `agents/security/security_agent.py` — inherits `BaseAgent`

### 2026-11-16 — Initial Skeletal Structure (Session 1)

**What was done:**
- Created full directory tree (32 directories)
- `requirements.txt` with pinned versions for all 7 tech domains
- `.env.example`, `.gitignore`
- **Backend** (`backend/`)
  - `main.py` → FastAPI entry point
  - `app/core/` → `config.py`, `security.py` (JWT + bcrypt), `application.py`
  - `app/db/` → `session.py` (async SQLAlchemy), `base.py`, `migrations_env.py`
  - `app/models/` → 10 ORM models: User, Agent, InfrastructureResource, ResourceRelationship, SecurityFinding, Policy, ActivityLog, AnomalyRecord, ApprovalRequest, RemediationRecord
  - `app/api/v1/` → `router.py` + 11 endpoint modules (all stubbed with 501)
  - `agents/` → 6 agent classes (orchestrator, discovery, security, remediation, governance, anomaly) — all methods stubbed
  - `modules/` → graph, policy (OPA client), scanning (Checkov/Trivy CLI), simulation (4 scenarios), observability (OTEL)
- **Infrastructure**
  - `terraform/simulated/main.tf` — 5 simulated resources with intentional misconfigs
  - `policies/opa/authz.rego` — base OPA authorization policy
- **ML**
  - `ml/anomaly_detection/train.py` — Isolation Forest training script (runnable)
- **Docker**
  - `docker-compose.yml` — PostgreSQL, OPA, Backend, Frontend, OTel Collector
  - `Dockerfile.backend`, `Dockerfile.frontend`, `otel-collector-config.yaml`
- **Tests**
  - `conftest.py`, `test_graph.py`, `test_anomaly.py`, `test_api.py`, `test_attack_simulation.py`
- **Scripts**
  - `setup.sh` (Linux/macOS), `setup.ps1` (Windows)
- `README.md`, `project-goals.md`

**Objectives satisfied (partially):** OBJ-1 through OBJ-7 (skeleton level)

---

## Next Steps (Phase 1 → Phase 2)

### Immediate (Phase 1 completion)
- [x] `InfrastructureDiscoveryAgent.discover()` — parse Terraform state (including uploaded `state_json`) or simulated HCL and upsert inventory via `InfrastructureResourceRepository`
- [x] `POST /api/v1/infrastructure/discover` & `GET /api/v1/infrastructure/` — infrastructure schemas, filtered/paginated REST endpoints, and API integration tests
- [x] `SecurityScanAgent.run_checkov()` / `run_trivy()` — async subprocess calls, result normalisation and finding upserts
- [ ] `InfrastructureGraph.build_from_db()` — wire to DB query
- [ ] Pydantic schemas (`app/schemas/`) for remaining endpoints (findings, agents, policies, approvals, remediation)
- [ ] Alembic initial migration (`alembic revision --autogenerate -m "initial"`)

### Phase 2
- [ ] `GovernanceAgent.authorize()` — full OPA integration with decision logging
- [ ] `OrchestratorAgent` — LangGraph `StateGraph` wiring all 8 nodes
- [ ] Auth middleware — JWT dependency on all protected endpoints

### Phase 3
- [ ] `AnomalyDetectionAgent.score()` — live scoring from DB
- [ ] `AttackSimulator` — implement all 4 scenario handlers
- [ ] React frontend — dashboard pages: Findings, Graph, Agents, Approvals, Logs

### Phase 4
- [ ] `RemediationPlannerAgent` — LLM-based proposal generation
- [ ] Human-in-the-loop interrupt in LangGraph orchestrator
- [ ] End-to-end integration tests

### Phase 5–6
- [ ] Performance tuning, documentation, evaluation against OWASP Top 10 for Agentic AI
- [ ] Final demo scenarios and report

---

## Status Legend

| Symbol | Meaning |
|--------|---------|
| ✅ | Complete |
| 🟡 | Skeleton / Stub |
| 🔴 | Not started |
| 🔵 | In progress |
