# QAForge — system architecture

Status: proposed v0.1 architecture (2026-12-04). This document is a design, not an implementation claim.

## 1. Design decisions

- LLM-free runtime: no model APIs, embeddings, cloud AI, or token billing. Rules, state graphs, deterministic seeded data generation, scheduling and explicit oracles drive the robot.
- Modular monolith first: one Python domain core shared by an HTTP API and separate browser-worker processes. Avoid microservices until a measured bottleneck warrants extraction.
- Local-first deployment: React/TypeScript/Vite, FastAPI/Python, Playwright Python, PostgreSQL, Redis/Celery, WebSocket progress notifications with REST replay, Docker Compose. Use synchronous Celery tasks with isolated Playwright lifetimes (or a documented async adapter); do not share browser objects across processes.
- PostgreSQL is the source of truth. Redis is a transport, not authoritative run state. Artifact storage starts on a local volume behind a storage interface; an object-store adapter is a later option.
- Only authorized targets. Exploration and test generation do not imply permission to execute actions. All target traffic goes through independently enforced policy.
- Deterministic planning and replayable inputs do not guarantee deterministic external websites. Record seeds, build IDs, browser versions, environment and evidence.

## 2. End-to-end architecture

```mermaid
flowchart TB
    U["Operator / CI"] --> UI["React dashboard"]
    U --> CLI["CLI / CI adapter"]
    UI --> API["FastAPI control plane"]
    CLI --> API
    API --> AUTH["Project authorization and policy"]
    API --> SCHED["Scheduler and run lifecycle"]
    API --> EVENTS["Progress stream + REST replay"]
    EVENTS --> UI
    SCHED --> DB[("PostgreSQL: projects, runs, graph, tests, findings")]
    SCHED --> Q[("Redis / Celery job transport")]
    Q --> WORKER["Isolated worker supervisor"]
    subgraph CORE["LLM-free autonomous engine"]
        direction TB
        FRONTIER["Coverage / risk frontier"]
        OBS["DOM, accessibility, network observations"]
        GRAPH["State fingerprint and transition graph"]
        PLAN["Seeded test generator / rules"]
        POLICY["Action and request policy gate"]
        EXEC["Playwright execution and replay"]
        ORACLE["Oracle engine: errors, contracts, invariants, baselines"]
        REPRO["Reproduction and deduplication"]
        EXPORT["Regression suite / Playwright exporter"]
        FRONTIER --> POLICY
        POLICY --> EXEC
        EXEC --> OBS
        OBS --> GRAPH
        GRAPH --> FRONTIER
        GRAPH --> PLAN
        PLAN --> POLICY
        EXEC --> ORACLE
        ORACLE --> REPRO
        REPRO --> EXPORT
        REPRO --> FRONTIER
    end
    WORKER --> FRONTIER
    AUTH --> POLICY
    EXEC --> NETWORK["Enforced egress: scope, DNS, rate, redirect checks"]
    NETWORK --> TARGET["Authorized application / isolated demo"]
    TARGET --> NETWORK
    OBS --> REDACT["Evidence redaction"]
    ORACLE --> REDACT
    REDACT --> ART[("Artifact store: traces, screenshots, sanitized logs")]
    GRAPH --> DB
    REPRO --> DB
    EXPORT --> ART
    WORKER --> DB
    DB --> EVENTS
    DB --> REPORT["Reporting / issue outbox"]
    REPORT --> INTEGRATIONS["Optional GitHub / Jira / Azure DevOps"]
    SECRETS["Secret references / ephemeral credentials"] --> WORKER
    DB --> API
```

Arrows describe data/control flow, not separate deployable services. Policy enforcement occurs at both action-planning and network boundaries, including replay and generated tests.

## 3. Responsibilities and interfaces

| Module | Responsibility | Primary contracts |
| --- | --- | --- |
| domain | Types, state transitions, invariants, deterministic hashing | Project, ScopePolicy, Run, Observation, State, Transition, Action, TestCase, Finding |
| explorer | Discover navigation, controls and candidate actions; plan bounded paths | observe(), propose(), choose() |
| graph | Canonical state fingerprints; store transitions and coverage | upsert_state(), record_transition(), frontier() |
| generator | Form boundary/equivalence tests, seeded pairwise cases, contract cases | generate(observation, policy, seed) |
| policy | Deny-by-default action authorization; independent network validation | authorize_action(), authorize_request() |
| browser | Isolated contexts, safe navigation, stable locators, capture and replay | execute(action), reset(), observe() |
| oracle | Evaluate explicit expectations and technical signals | evaluate(observation, expectation) |
| reproduction | Replay from clean state; compare signatures; deduplicate | reproduce(candidate), fingerprint_finding() |
| orchestration | Scheduling, leases, budgets, cancellation, retry, checkpoint | start(), claim(), heartbeat(), cancel(), recover() |
| storage | DB transactions, event log, artifact retention | repositories, artifact-store adapter |
| reporting | Export evidence, executable regression tests, optional issue adapters | report(), export(), publish() |
| api/web | Projects, run controls, live dashboard, graph and findings | versioned REST + event stream |

The core must not import FastAPI, Celery, React or database adapters. Adapter boundaries use typed interfaces. Keep policy evaluation side-effect free where possible; execution independently rechecks it.

## 4. Autonomous run lifecycle

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Running
    Running --> Pausing
    Pausing --> Paused
    Paused --> Queued
    Running --> Completed
    Running --> Failed
    Running --> BudgetExhausted
    Running --> Cancelling
    Queued --> Cancelling
    Paused --> Cancelling
    Pausing --> Cancelling
    Cancelling --> Cancelled
    Completed --> [*]
    Failed --> [*]
    BudgetExhausted --> [*]
    Cancelled --> [*]
```

Running contains discover → propose → authorize → execute → observe → evaluate → persist → choose next action. Reproduction is a bounded subtask. BudgetExhausted is distinct from coverage complete. Worker crashes leave recoverable leases; expired leases may requeue only replay-safe operations. Unknown outcome of a mutating action requires reset or operator review, never blind retry.

Each action carries project/run IDs, state ID, locator strategy, action type, preconditions, allowed effects, timeout, seed and policy version. Persist action intent before execution and result after execution. Scheduler enforces per-project concurrency, global worker limit and no duplicate scheduled run. A cancellation request stops new actions immediately and closes browser resources within a bounded grace period.

## 5. State graph and exploration

Fingerprint normalized origin/route, semantic DOM structure, accessibility roles/names, meaningful form/control state and configured application state; ignore only declared volatile fields (timestamps, random IDs, etc.). Preserve distinct business states even if URL is identical. Store canonical representation alongside hash to detect collisions; fingerprint version is part of the key.

Use bounded breadth-first search first, then weighted frontier: unvisited actions, changed states, historical confirmed failures, age and cost. Deterministic tie-break with seed. Cap depth, unique states, actions per state, requests, duration, retries and repeated equivalent transitions. Detect pagination/cycles, modal loops and unbounded query parameters. Never infer total application coverage from discovered states alone.

Replay a path in a fresh context using role/label/test-ID locators, with strict uniqueness. If the expected state is not reached, record replay divergence rather than silently substituting a similar flow. Selector healing is a separate suggestion until semantic equivalence is demonstrated.

## 6. Oracle and finding model

Explicit oracle sources in descending authority: configured assertion or contract; declared HTML/schema constraint; stable technical failure; baseline anomaly. A network error, console message or visual change is not automatically a business bug. Use classifications confirmed technical/contract violation, suspected anomaly, flaky, resolved and blocked. Confirmation requires an applicable oracle and independent clean-state reproducibility (default 2 of 2 replays after initial observation). Preserve evidence and scope. No invented expected business outcome.

Finding fingerprint includes project, oracle ID/version, canonical state, normalized failure signature and relevant input class. Track occurrences separately. Screenshots/traces use redaction, access control and retention. Baselines are approved/versioned; never auto-accept a regression.

## 7. Persistence and API

Core entities: Project, ScopePolicyVersion, Environment, Run, RunEvent (monotonic sequence per run), State, Transition, TestCase, TestExecution, Finding, FindingOccurrence, Artifact, Schedule, IntegrationOutbox. IDs are opaque; all project-scoped reads/writes enforce ownership. Use schema migrations. Store normalized evidence and artifact metadata, not raw secrets.

Proposed API: POST /api/v1/projects; POST /projects/{id}/runs; GET /runs/{id}; POST /runs/{id}/cancel; GET /runs/{id}/events?after=; GET /runs/{id}/graph; GET /runs/{id}/findings; GET /findings/{id}; POST /findings/{id}/export. All abbreviated routes share /api/v1. Later: schedules and integration outbox. Mutation APIs accept idempotency keys; error responses are structured. WebSocket progress is advisory; clients reconnect using persisted event sequence and REST replay. Artifact access uses authorized IDs, never arbitrary paths.

## 8. Proposed repository layout

```text
backend/
  qaforge/
    domain/  explorer/  graph/  generator/  policy/
    browser/  oracle/  reproduction/  orchestration/
    storage/  reporting/  api/
  tests/
frontend/
  src/
  tests/
demo/                 # controlled target with deliberate defects
tests/e2e/            # full stack acceptance
infra/                # deployment config
docs/
.github/workflows/
compose.yaml
```

This layout is proposed; create only directories that contain working code in each milestone. Dependency versions and lockfiles are selected and verified at implementation time. Start with Chromium; expand browsers after the core flow is reliable.

## 9. Deployment and scaling

Local Compose: dashboard/API, worker, PostgreSQL, Redis, demo and private artifact volume. Bind control plane to loopback by default. Dedicated isolated browser worker with no Docker socket or host secrets. Network policy denies arbitrary egress; demo access requires explicit isolated development policy. Production deployment requires authentication, tenant isolation, quotas, TLS, backups and hardened egress before exposure. Scale workers independently when measured; no public SaaS claim before multi-tenant validation.

See [requirements](REQUIREMENTS.md), [security](SECURITY.md), [validation](VALIDATION_PLAN.md) and [implementation plan](IMPLEMENTATION_PLAN.md).


## Current implementation checkpoint — M1 (2026-12-04)

This section describes the implemented local reference environment; the main architecture remains the proposed target design. M0 and the initial dashboard/lifecycle passed maintainer local acceptance (38 M0 tests and 55 M1 script checks in recorded runs). PNG previews and directed graph acceptance passed as reported by the maintainer; TypeScript regression export is implemented, validation pending.

- The React/Vite build is served by FastAPI from the same origin. Authentication uses a single local operator Bearer token held in browser memory. The API is published on loopback; the database is not published.
- PostgreSQL is authoritative for completed reports (JSONB), fixture jobs, job status events and, in migration 003, bounded fixture PNGs (BYTEA). Event sequence replay is implemented over REST polling, not WebSockets.
- The trusted foreground PowerShell dispatcher claims a job through the internal CLI, creates a dedicated unprivileged network-none Chromium container, polls the job state, copies its output and verifies removal before acknowledging completion. The API and browser do not receive the Docker socket. Redis/Celery is not implemented. Fixed leases fail closed on expiry until explicit operator recovery.
- Evidence ingestion happens after successful report commit, via a separate trusted CLI operation. It verifies report association, PNG signature, size and digest. An authenticated GET addressed by run UUID and digest revalidates the bytes and returns a PNG without caching. No arbitrary path or HTTP upload interface. Historical reports can lack image bytes; no automatic backfill, image redaction for external targets, or retention policy.
- Graph rendering consumes persisted states/transitions; node selection filters connected edges. The currently supported layout and oracle assumptions are specific to the four-state synthetic fixture.
- External targets, project-level authorization, generalized test generation, replay/export, distributed scheduling and production security remain outside the current validated slice.

See [M1 validation](M1_VALIDATION.md) for executable commands and [development progress](PROGRESS.md) for actual evidence.

The regression exporter uses a fixed TypeScript template from persisted, confirmed fixture findings and observed verified paths. It is an authenticated source download, not a code-execution endpoint. A separate local test-only image checks the generated tests against both fixture modes under network-none isolation. Individual UI replay jobs and external-target export remain planned.

Focused replay (migration 004) reuses the same exclusive job lifecycle and supervised network-none browser with a persisted source run/state and validated path. A replay visits only that path twice; its terminal result and event commit together, without creating or changing a full report. Focused replay functional acceptance passed 94 maintainer-reported checks. A spurious PNG-import warning on replay-only jobs was corrected by guarding import to full exploration jobs; the warning regression gate passed with 98 maintainer-reported checks.


Persisted browser activity (migration 005) is separate from durable job lifecycle events. The isolated browser emits structured, allowlisted events to stdout. The trusted host dispatcher polls the container logs, submits a bounded contiguous prefix under the active lease through a local CLI, and receives it in PostgreSQL before terminal job commit. The authenticated REST endpoint supports cursor pagination; the dashboard polls independently. Partial telemetry is possible on forced stop, and historical jobs are not backfilled. No browser-to-control-plane network connection, additional dependency, or WebSocket transport was added. Activity acceptance passed as reported by the maintainer (117-check gate).

Dispatcher interruption recovery is host-side and fail-closed. Before claiming queued work, a restarted foreground dispatcher enumerates expired leases, inspects and removes only the exact orphan container name associated with each expired fixture job, verifies absence with an independent Docker query, and then records idempotent cleanup acknowledgement in PostgreSQL. An interrupted job remains failed with `lease_expired_recovered`; no automatic requeue occurs and its persisted activity is retained. Cleanup and queue continuation were validated with live Chromium in the 241-check fixture gate. This is not a general checkpoint/resume protocol and does not make arbitrary mutable target operations retry-safe.


Execution budgets (migration 006) are stored with each job and validated at the API, database and trusted worker-result boundary. The dispatcher transmits immutable limits to the existing supervisor and browser guards. The existing caps are not increased. A budget-exhausted job retains a local partial envelope and persisted activity but cannot create a successful full-run report. Docker and process cleanup overhead is distinct from the worker deadline. Local validation pending.


The configurable execution budget gate passed 143 maintainer-reported checks. Migration 007 adds persistent single-operator fixture projects, immutable default budgets and a fixed scope version. Existing jobs and reports map to Default fixture; new jobs and reports retain project association, and focused replay inherits the source project. Project filters organize history, not access control. The fixed scope is derived from the existing fixture allowlist and no external target execution is enabled. Project gate passed 159 maintainer-reported checks.


Migration 008 introduces an opt-in stateless synthetic form scope. The deterministic generator reads the approved DOM schema, selects finite cases from the versioned form contract and invokes typed browser fills and a single verified submit. Browser request authorization and the fixed proxy enforce exact route/method/payload independently; the endpoint performs no persistent mutation. Actual HTTP outcomes and two independent reproductions of unexpected outcomes determine classification. Form results are embedded in the full report, with separate API/dashboard presentation and combined finding counts. Navigation-only project behavior and historical reports are preserved. Form generator and contract-oracle acceptance passed 179 maintainer-reported checks. Form-specific individual replay passed the 197-check gate as reported by the maintainer; form screenshot evidence is implemented, awaiting local validation.

Form-specific Playwright export uses a fixed template populated only from the approved synthetic form contract after validating the persisted confirmed observation and its two matching replays. The generated test independently checks exact DOM form controls, one authorized POST and the healthy response status. It runs only in the isolated fixture harness and is served via an authenticated source-download endpoint. Form export acceptance passed the full 179-check gate at 95ad46e.

Focused form replay reuses the existing job queue and source association without a migration. A namespaced source case resolves to the validated fixed form contract, and only the selected case runs twice through the independently enforced synthetic POST policy. Results persist on the replay job, separate from the original full report. Form activity is accepted only for approved form execution plans. Acceptance passed 197 maintainer-reported checks.

Form screenshot evidence extends the existing report metadata and authenticated BYTEA store, without a migration. Full form runs retain at most one actual response screenshot from the second matching reproduction of a confirmed case; historical metadata remains compatible and focused replays create no images. The combined trusted bundle is bounded to three PNGs and 3 MiB encoded input, with per-image size and digest checks. Local validation pending.

Same-route semantic discovery slice: a fixed catalog dialog is now opened by a real, explicitly authorized button click. The worker verifies a unique approved DOM control and closed-to-open dialog state, retains the same URL with a distinct versioned semantic identity, and records a typed open_dialog edge. The browser guard blocks requests during the semantic operation; no new network permission or POST is introduced. One extra action and state count against the existing budgets. New full fixture runs expect five states and eight transitions (four URL states/seven navigation edges plus one dialog state/edge); prior reports remain readable/importable with their original four/seven graph. Focused replay paths do not execute dialog discovery. Full job commits require the new semantic version. The State explorer shows the extra node/edge and source document status; Execution flow shows Opening dialog / Dialog opened (same URL) without inventing a network response. Existing light design is retained.
Semantic identity extends the report graph without a database migration. The existing URL-deduplicated navigation frontier remains distinct from this bounded one-step semantic discovery. No general modal exploration or automatic application-specific action inference is claimed. Local validation pending.

## Local dispatcher exclusion — independent review

Independent review of Copilot commit 834666421a914ac9b9f571a11fcd5877c4b81cd5 identified a stale-start race: a live suspended host dispatcher could resume Docker run after another dispatcher had reconciled an expired lease. M1 now uses a Windows named mutex scoped to the local Compose project, shared across processes/checkouts on the same host, held across reconciliation, claim, container creation/start, cleanup and completion. A busy dispatcher returns without touching the queue; an abandoned mutex permits reconciliation after owner death. Browser creation is inert (docker create), and a transaction checks the original lease token and running/cancelling state before a separate docker start using the full immutable container ID. Cleanup operates on immutable IDs and verifies absence before acknowledging completion. The previous trusted manual recover command remains an operator-only control, not a way to bypass the host mutex while a dispatcher may still resume. A delayed create after host death can leave a stopped container requiring cleanup; it cannot start a browser without the separate authorized startup step. This is a cooperative single-host Windows dispatcher design, not multi-host fencing, not protection against an administrator invoking Docker or legacy dispatchers, and not a guarantee of zero actions after a cancel request. Stop all old dispatchers before upgrading. No network permissions, runtime dependencies, migration or frontend changes.

Copilot reported 241 script checks passed; its exact full console output has not been supplied. Static inspection confirms all four observation-policy pytest cases remain in Test-M1.ps1, notwithstanding their omission from the summary. Ten additional checks cover wrong/expired/current lease and cancel authorization, a competing real PowerShell dispatcher during a simulated paused pre-create claim, independent absence of both containers, real active-browser exclusion, attempted restart of the removed immutable ID, and unchanged job/event history on repeated recovery. Expected 251 script checks; 63 pytest cases expected unchanged. Local Windows/Docker execution pending; agent inspected source and test changes but has not executed the gate. EPIPE diagnosis remains next after acceptance. No GitHub Actions, merge or release.

## Shared deadline and cooperative browser teardown

Deadline/teardown increment: supervisor and worker now share an absolute monotonic deadline including Python/Playwright startup. The fixed worker checks that deadline before browser launch and bounds launch timeout by remaining time; a final check prevents success after the deadline. On timeout or cancellation the supervisor notifies the fixed worker through a private stop marker and reserves 350 ms of the existing 500 ms process-group cleanup grace for cooperative Playwright teardown. If the worker does not exit, SIGTERM and SIGKILL remain mandatory fallbacks within the original grace/reap bounds. Supervisor status is not converted into success when a cooperative worker exits zero. No exploration budget extension, changed report schema, new dependency or UI change.

Maintainer reported 'M1 acceptance: 251 checks passed' with retained disposable project artifacts qaforge-m1-test-a751f775; exact detailed log and measured timings not supplied. This confirms the previous dispatcher exclusion gate as maintainer-reported. New gate still expects 251 script checks, and 69 pytest cases (32 regression, 7 HTTP, 8 isolation, 4 observation, 8 dashboard/API, 4 export, 5 form policy, 1 form dashboard). Four added supervisor cases exercise cooperative deadline/cancel, unresponsive fallback, and an already expired absolute deadline. Two added isolation cases exercise real cooperative Playwright pipe closure without EPIPE and one-second full fixture deadline with explicit EPIPE observation and worker report availability. The latter requires incomplete outcome and no surviving browser/driver, but does not hide or silently tolerate an EPIPE as resolved: pytest -rP exposes the captured diagnostics. The suspected cause is concurrent process-group teardown and pipe closure; no root-cause reproduction or definitive fix is claimed. Docker is unavailable to the agent, and direct checkout failed DNS; actual isolated acceptance remains pending. Forced termination can still produce diagnostics. No GitHub Actions, merge or release.


## M2 development branch — immutable fixture environments and cross-run read models

Migration 010 introduces fixture_environments. Each legacy project receives one default Synthetic fixture environment using its project UUID, original scope, limits and creation time. Existing jobs and full reports acquire environment_id; composite foreign keys enforce project membership. The original stored report JSON, SHA-256, job IDs, run IDs and evidence are not rewritten. Project creation atomically creates the default environment. Additional immutable fixture environments have independent names, scope and saved limits; 20 maximum per project, case-insensitive unique names and idempotent creation. Environment policy can only equal or narrow project authorization. Legacy API calls without environment_id retain default behavior; replay inherits the recorded source environment and rejects explicit mismatch. Queue claims and report commit derive scope from that environment. No tenant isolation or external targets. Build identifiers and versioned external configuration remain planned.

Authenticated GET/POST /api/v1/projects/{project_id}/environments and GET /projects/{project_id}/environments/{environment_id}; jobs/runs list endpoints accept project_id + environment_id, with explicit project requirement and membership check. Job mutations accept environment_id; all-environment browsing omits this filter, but UI requires a concrete environment for new full jobs. Settings shows the selected policy and saved limits; the project retains its authorization upper bound.

GET /api/v1/projects/{project_id}/insights returns fixture-insights-v1 over at most the latest 50 completed reports within scope (51st row detects truncation). Logical state identity includes project, URL and semantic state; original state IDs, HTTP statuses, signals, run and environment remain on observations. Transitions aggregate only observed typed edges and retain source runs. Findings group confirmed navigation oracle/version, URL, HTTP status and normalized signal signature; form groups use contract, case and expected/observed status. Each occurrence retains source run/environment/import timestamp and exact state/case identifier. No lifetime first/last claim, resolved status, cross-environment identity for arbitrary external URLs, coverage percentage or executable merged path. This is a bounded read model over existing immutable reports, not the proposed full persistent FindingOccurrence schema. Future external identity/build/baseline designs must preserve these distinctions. Independent sidebar modules consume this read model; per-run tabs retain original graph, forms, evidence and replay/export. Reports remains per-run JSON export.

Backup support recognizes schema v9 (seven tables) and v10 (eight tables, including environments), verifies exact public table set and schema version and rejects mismatched archive/fingerprint. Old trusted v9 archives remain verifiable without upgrading them. Actual v10 backup and migration acceptance pending reference-host execution; do not upgrade a persistent workspace until disposable gate and backup procedure are reviewed.


### Independent M2 preflight and UI probe
Pure target_scope.ProposedReadScope and validate_ipv4_answers have no network calls or API activation. The eventual external adapter must enforce authorization, pin resolved destination, TLS identity, redirect and method/path policy independently of browser callbacks, and deny unsupported DNS/IP forms. The separate ui_probe.inspect_page adapter evaluates fixed read-only browser code on controlled static documents and validates a bounded minimized snapshot. It currently has no job/report integration. Snapshot-local DOM ordinals are neither stable identities nor executable locators. Rule version and typed output enable a later explicit report contract without expanding the existing fixture observation schema prematurely.


M2.3 independent component sequence (inactive): ReadPolicy -> trusted ReadApproval -> ReadAdmission (reserve attempt, validate supplied answer set, recheck approval) -> target_transport.read (numeric IPv4, TLS hostname, bounded exact GET). The admission counter is local to one session; it is not the durable queue lease. The future gateway must execute outside browser trust, enforce independent network restrictions and deadlines, and persist approval lifecycle via a separately tested storage boundary. No new schema or runtime integration in this increment.


The inactive target_deadline primitive supervises one trusted spawn child and returns a fixed outcome only; it is deliberately not yet wired to target_transport.read. Real loopback TLS fixtures test the existing transport using a test-only mapped socket, with actual TLS verification. Future separate gateway must own durable approval/session binding, egress and complete deadlines, and deliver bounded minimized responses through a typed interface; no general-purpose child command exposed.


Schema 11 target_read_policies stores immutable configuration and approval lifecycle for project/environment with composite FK. m2_targets is local API persistence; target_configuration provides pure validated representation, target_authorization defines inactive transport policy. Runtime jobs do not reference or consume this table. A future gateway requires explicit durable run/approval binding and independent network boundary; status approved alone is never permission to execute in this increment. Backup manifest v3 includes the ninth table and v9/v10 remain readable.


Inactive static bridge design: browser process in network-none worker -> bounded AF_UNIX request -> separate trusted broker -> exact independent scope check -> controlled static document callback. Broker response is status plus UTF-8 HTML; no upstream headers. Fixture-only broker acceptance uses dedicated internal Docker network and socket volume. Actual HTTPS transport, resolver, trusted approval-to-run binding and process deadline/cancellation are not yet integrated. Static JS-disabled rendering is not full exploration of an SPA.


Schema 12 prototype: trusted control plane SessionIntent -> target_read_sessions (one session per exact approval, database deadline, persisted attempts, terminal state) -> atomic reserve -> validated resolution/pinned HTTPS -> liveness before dial and before release. Not connected to browser or job API. Browser remains network-none; actual trusted broker egress, durable session-to-process binding and deadline enforcement remain open. No raw target response stored by ledger.


Inactive controlled static pipeline: fresh DB claim -> monotonic supervised broker -> atomic read reservation -> pinned verified TLS HTML -> Unix-socket document -> OS-isolated Chromium -> deterministic BFS over discovered exact approved anchor paths -> minimized typed observations and observed-link edges. No raw target response persistence, external report importer or SPA semantics. Test TLS address mapping confined to fixture harness. Reference-host integrated gate pending; schema remains 12.


Controlled supervised static pipeline accepted at c90d7c0 (45 pytest, four checks). New inactive read_bound_static -> reviewed immutable IPv4 binding/fingerprint -> durable reservation -> native exact-host resolver -> numeric destination check -> pinned verified HTML TLS -> minimized static document. No active launcher, egress firewall or persistent address provisioning yet; OS isolation must be independent of this application control.


Planned production topology separates durable DB/resolver control plane from a dedicated numeric HTTPS connector with default-deny kernel egress and trusted local IPC. Browser remains network-none. New inactive nftables renderer and internal-only namespace fixture verify the kernel control independently of application code. Actual connector provisioning and integration remain open; no production launch.


Inactive split transport: isolated browser -> existing document IPC -> trusted DB/resolver control plane -> dedicated private connector IPC with exact committed ordinal and numeric destination -> verified TLS connector. Connector plan binds session and reviewed egress, no DNS/DB operations, no direct fallback. Kernel fixture accepted; actual combined namespace launch and socket provisioning pending.


TargetTopology fixture combines browser network-none, storage-only durable broker and separate kernel-filtered connector namespace using two isolated private IPC volumes. Separate internal TLS upstream and denied canary; connector has certificate-only trust and no database or TLS server key. Test-only logical-to-private numeric dial mapping. Combined Docker gate pending; product provisioning not active.


Schema 13: isolated static browser produces minimized typed observations; trusted supervisor validates exact BFS prefix, scope, durable attempt budget and completed session before inserting one immutable controlled-fixture report per session. Separate scoped read-only API; no general upload, confirmed-finding classification or live launcher. Combined topology accepted; report persistence gate pending.


Schema-13 controlled report persistence accepted by owner. Reports workspace adds a read-only Static observations view alongside existing Fixture reports, using scoped list/detail API and actual target origin; no merge with fixture findings/coverage. Scope-keyed and abortable data requests, JSON export of exact persisted detail, explicit source provenance. UI acceptance pending; no new schema.


Trusted static launch manifest: canonical bounded plan, exact session/policy/egress binding, reviewed addresses, budgets and preparation expiry, separate trusted host digest. Nonmutating prepare/check; atomic live revalidation and fresh ledger claim only at launch. Host retains exact artifact; no new DB schema or product execution yet. Production provisioning remains pending.


Manifest-driven controlled topology now stages one canonical plan into a private readonly volume shared by the independent roles. Broker atomically claims that exact plan, generic isolated Chromium worker derives start/page/time limits from it, and trusted report import uses the decoded plan. Existing controlled fixture broker/connector still use fixed counts and test numeric mapping; general production lifecycle and provisioning remain inactive. Schema unchanged.

M2.3 host terminal control: the controlled manifest broker now serves its private document socket until a trusted host decision or deadline instead of a fixed number of connections. The host checks browser exit and broker liveness before publishing an atomic write-once marker in the broker-private filesystem, through a digest-checked CLI. The supervisor closes the existing ledger according to the terminal decision only after successful child exit; failure and timeout cannot be overridden. Connector/upstream and network routing remain synthetic; cancellation/recovery and general host lifecycle are not yet integrated.

### M2 controlled lifecycle and analysis batch

Shared manifest-bound broker and connector roles retain isolated sockets, trusted terminal signaling, and fixed controlled fixtures. The controlled host gate exercises native cancellation and expired interrupted-session recovery with exact ownership/identity cleanup. Schema 14 binds the claimed manifest digest durably to the session; legacy unbound reports are preserved without fabricated provenance. Comparison is a read-only scoped report operation with strict compatibility and evidence validation. OpenAPI preview parses bounded supplied JSON locally and intersects exact GET paths with configured target policy; it grants no permission or execution. General production host launch, journal, public routing and deadline guarantees remain pending.

### M2.5 persistent test library

M2.5 first vertical slice: persistent Test library under TEST AUTOMATION, schema 15. Discover replayable confirmed navigation/form cases in latest 50 scoped reports; explicitly save up to 100 immutable case references per environment. Source report SHA-256 and derived replay plan SHA-256 are verified on save/list/export/replay. Composite database FK enforces exact source scope. Save is idempotent by source identity. Exports reuse existing safe TypeScript exporters, and single-case replays reuse the existing bounded dispatcher/idempotency and environment limits. No script upload, new network permission, suite execution, editing/deleting, baseline or build identity yet. One new scoped table references an immutable fixture source; never stores arbitrary executable text or accepts caller-supplied actions. Existing worker/export boundaries remain unchanged.

### M2.5 immutable suite execution groups

M2.5 immutable Test suites: ordered 1–10 saved test IDs per suite, up to 20 suites per environment, explicit clean/defective fixture mode, scoped composite FKs for membership and job identity. A suite launch is a single transaction under the existing queue advisory lock, using the existing validated enqueue implementation and rechecking saved provenance. Queue capacity and any invalid member abort the entire group. Retried create/launch keys preserve exact identities. Group history presents each job and aggregates actual replay evidence as queued/in_progress/terminal with not_observed/reproduced/incomplete outcome. Failed/cancelled/inconclusive members prevent an all-clear. No new external action authority, custom scripts, suite editing/deletion, suite-wide cancel, scheduling or build identity. Four normalized tables bind suite members, execution groups and exact existing job IDs. The queue lock and DB transaction span all inserts; no new dispatcher process or browser executor.

### M2.5 regression baselines

M2.5 Regressions: optional operator-supplied ASCII build_ref on fixture suite runs, one immutable baseline per suite chosen explicitly from fully observed terminal labelled runs, scoped comparison against terminal labelled candidates, including incomplete ones. Comparison requires same ordered test membership, source report/plan hashes and execution budgets, and rechecks saved provenance and actual persisted job plan digest. Newly reproduced, no longer observed, unchanged and incomparable are distinct; failed/cancelled/diverged cases cannot establish absence. Old runs stay unlabelled. Build labels are not attested build identities; results compare synthetic fixture modes only, not real versions or proof of a fix. No baseline replacement, cross-environment comparison, real target execution or new worker authority. Schema 17 adds a nullable label and a scoped baseline pointer to a suite run. Comparisons are derived, not persisted as defect verdicts.

### M2.6 observed HTTP status assertions

M2.6 API testing first vertical slice: read-only OpenAPI GET status assertions against existing manifest-bound completed controlled static observations. Uses the existing bounded JSON preview, exact scope and canonical report digest/structure check. Distinguishes declared, undeclared and unverified statuses; skipped operations counted without exposing excluded strings. No new target connection, no contract persistence, no arbitrary executable input. A declared 404 is not a healthy response and an unvisited path cannot pass. Response is bound to session, target, policy, manifest, report and exact raw contract SHA-256. This checks observed HTML document statuses (currently 200/404/500), not live JSON API calls or response schemas. UI appears in Test automation; requires a saved observation in a specific environment. Schema stays 17. The API reads the existing target report/session/policy join and computes results without inserting rows or calling a connector. No change to network authority.

### M2.6 standalone synthetic JSON runner

M2.6 standalone synthetic JSON contract runner: exact fixed logical origin http://qaforge-api.invalid and three fixed GET paths, actual HTTP to an ephemeral IPv4 loopback server without forwarding, caller-selected clean/defective fixtures, bounded 16 KiB raw contract and response, one request per declared path (up to three), no retries. Strict explicit OpenAPI 3.1.0 subset, exact response statuses, application/json, shallow object required fields, boolean/integer/string/null types, scalar const and additionalProperties boolean; unsupported input rejected rather than ignored. Report includes only fixed paths, HTTP status, assertion outcome, mode, exact contract hash and admission counters, never response values. Clean fixture matches three assertions; defective fixture has constant mismatch, scalar type mismatch and undeclared 503. Completion and all_matched are separate; CLI exit 0 means execution complete, not assertions passed. Existing API/web/dispatcher and schema 17 unchanged. No general OpenAPI validator, arbitrary URLs, external DNS/egress, live API route or durable job persistence yet. Separate standard-library loopback transport; existing HTML fixture and TLS gateway unchanged.

### M2.6 durable fixed JSON jobs

M2.6 durable fixed JSON jobs: schema 18 extends fixture_jobs with job_kind (historical browser default), fixed contract digest, minimized API result and result digest. Existing global queue capacity, advisory lock, host mutex, claim/lease, start authorization, cancellation, verified container removal, stale lease recovery and terminal event protocol are shared. API job uses the immutable code-defined fixture-json-v1 preset (three exact synthetic loopback GETs), explicit clean/defective mode, fixed 3 actions/requests, 1 state slot and 5-second supervised deadline; environment defaults must accommodate the fixed budget. Worker runs under existing isolated Docker settings, without browser, external network, DB credentials or raw response persistence. Trusted completion validates exact report schema, source, mode, digest, member order, HTTP statuses, assertion classification, counts and transport audit. Completed means execution finished, not all assertions matched. Invalid completed report fails closed; cancelled or failed jobs have no completed result. New scoped API route queues/lists fixed JSON jobs with shared idempotency keys. API testing launches and lists jobs; Test runs exposes JSON-specific results and lifecycle, not browser activity. No user-supplied contracts or URLs in this durable path, no new network permission or public targets. The existing offline OpenAPI status checker and standalone bounded contract parser remain available. Schema 18 uses columns on fixture_jobs instead of a separate dispatcher/queue. The existing browser report and suite history are deliberately not extended with API results.

### M2.6 reusable synthetic API contracts

M2.6 reusable synthetic contracts: schema 19 adds fixture_api_contracts and a nullable job foreign key bound to exact project, environment and contract SHA-256. Per-environment immutable catalog capped at 30; unique case-insensitive name and canonical content digest; same exact name/content save idempotent, conflicts refused. The existing bounded OpenAPI 3.1 subset is retained (up to 16 KiB, one to three exact synthetic loopback GETs only), descriptive info/description discarded, required list sorted and optional additionalProperties normalized before canonical hashing. Supported assertion values remain operator supplied; no credentials or real customer data are appropriate. API testing can paste/save/select a contract and enqueue either saved or original built-in preset. Dispatcher obtains the exact bytes from the trusted claim, verifies SHA-256, copies via a temporary host file into the inert isolated container, deletes the host temporary file in finally, and rechecks authorization before start. A hard host loss during staging may leave that non-secret synthetic temp file for operator cleanup. No contract bytes in worker argv or public list/result responses; worker independently checks canonical bytes and digest, runs a private supervised copy, and completion validates operation membership, counts, status classifications and exact stored contract digest. Existing queue, budget ceilings, cancellation, recovery and browser flow unchanged. Synthetic-only; no external URLs or network permissions added, no edits/deletes, no general JSON Schema validation or arbitrary live API testing.

### Bounded scalar assertion extension

M2.6 bounded scalar assertion extension: existing synthetic OpenAPI 3.1 subset now accepts integer minimum/maximum/exclusiveMinimum/exclusiveMaximum (integer bounds within ±10^12), string minLength/maxLength (0–256 Unicode code points), and homogeneous unique scalar enum of 1–16 members. Boolean is not integer. Rules with unknown keywords, invalid types, contradictory integer/string ranges, unsatisfiable const or enum intersection are rejected; regex, arbitrary expressions, decimals, nested schemas and full JSON Schema remain unsupported. Existing type/required/additionalProperties structural checks precede value checks. New rule violations map to existing value_mismatch classification, and prior contracts/results keep canonical bytes, digest and shape. Enum order is retained in canonical bytes. No change to fixture paths, host dispatcher, UI, DB schema 19 or external authorization.

### Controlled JSON TLS transport prototype

M2.6 controlled JSON TLS prototype: ConnectorPlan retains the original HTML digest and default behavior; optional JSON binding switches the digest domain to connector-json-v1 and requires the separate JsonDocument type. Transport accepts exactly application/json, one unambiguous bounded Content-Length, identity encoding and nonredirect final HTTP status; body cap 16 KiB, explicit Accept header, no cookies/credentials/redirects/retries. A distinct immutable JsonProbePlan binds a canonical synthetic contract to the exact session, project, environment, policy, egress, budget and contract digest. It accepts only the existing controlled example.com fixture logical origin and 1.1.1.1 logical address with the exact synthetic contract path allowlist and matching total attempt cap. These public-looking values are test identities, mapped to loopback only by the test child; never authorize real traffic to them. observe_json uses trusted reserve and still_valid callbacks around the private connector exchange, checks the absolute IPC deadline, and returns only minimized status/outcome and plan/contract digests. No body/header persistence or release to browser. This is a one-read primitive with a bounded total ordinal stream; it does not yet orchestrate one read per contract operation, claim a persistent JSON-specific manifest, run under a dedicated kernel firewall, or expose a CLI/UI/API route. No external execution enabled. Static manifest is not a JSON launch authorization.

### Controlled JSON launch and ordered admission

M2.6 controlled JSON launch increment: distinct canonical controlled-json-launch-v1 manifest with preparation/expiry, exact canonical contract, scoped session/approval and egress binding, fixed fixture-only origin/address, budget and contract digest. The JSON connector profile is bound to the complete launch manifest hash, not the untimed probe hash. Trusted preparation/check are nonmutating; atomic fresh JSON claim reuses target_read_sessions.launch_manifest_sha256 and the existing advisory/environment/target/session locks, no schema migration. Dedicated reserve_json/still_valid_json enforce the exact claimed manifest, next canonical contract member and committed ordinal; duplicate/out-of-order requests and revoked/closed sessions fail closed. Existing generic internal ledger functions remain trusted legacy interfaces and are not an untrusted authorization boundary; the JSON harness exclusively uses the dedicated functions. No general launcher or public API added. The batch observes exactly one GET per contract member or fails without a completed batch, returning minimized status/outcome and digests only. The disposable native harness provisions a private internal TLS fixture network and separate DB-only broker, applies nftables before starting the connector, verifies positive canary baseline and blocked canary packets, stages the plan once read-only, executes two real TLS GETs and validates host-observed exit/cleanup and committed reservations. Native PG controls include nonmutating preflight, stale/revoked/duplicate claims, exactly one concurrent claim, live revocation and terminal refusal. JSON observations are retained as a minimized local acceptance artifact only, not imported into target_static_reports; static report ingestion is denied for this JSON manifest. No public traffic, arbitrary target launcher, persistent JSON report catalog, or generalized JSON-specific recovery/host journal yet. Schema 19 unchanged.

### Controlled TLS JSON report history

M2.6 persistent controlled TLS JSON reports: schema 20 adds separate target_json_reports keyed to the durable session. Only a trusted local importer with an explicit cleanup_verified acknowledgement accepts the exact canonical claimed JSON launch and completed session with all reserved members. Strict report envelope, exact ordered operation identity, legal status/outcome pairs, count consistency, and no extra fields. Exact retries are idempotent and changed reports refused; HTML reports are separate. A bounded private manifest is retained for read-time integrity validation and contains synthetic contract definitions, not upstream response bodies. Authenticated read-only list and detail endpoints are strictly scoped to project/environment, revalidate the canonical manifest, session and contract identities, report shape and digest, and never expose the private manifest. API testing shows recent controlled TLS JSON evidence and matched/mismatched operations. This is structural and provenance validation of trusted host observations, not independent proof of response contents or verified user identity. No external target execution, arbitrary URL launcher, HTTP import endpoint, raw body storage or new network authority. No historical report backfill.

### Controlled JSON interrupted-session recovery

M2.6 controlled JSON interrupted-session recovery increment: JSON-specific recovery wrapper decodes the canonical manifest and delegates to the existing durable expired-session transition with exact digest and trusted cleanup acknowledgement. Shared host cleanup now supports the explicit JSON role profile, preserving static as default. The five disposable JSON containers carry session, manifest and project ownership labels; discovery cross-checks exact role names and immutable IDs, validates all labels before deleting any role, then verifies absence and allows an idempotent empty retry. The native recovery branch claims a 20-second session and pauses after the first real admitted TLS GET; host kills the broker and checks one upstream read, one durable consumed reservation, no terminal report, denial of duplicate claim, wrong manifest, missing cleanup and premature recovery. Wrong host ownership digest must refuse before deletion. After exact role cleanup and expiry, recovery marks the existing row failed, retains spent budget, and refuses relaunch, later admissions, terminal success rewrite and report import. No schema change, no new HTTP route, no automatic restart, no public target execution. This remains a disposable controlled harness, not a general launcher, a crash-safe host journal, or automatic recovery across a complete host failure. Network/volume cleanup remains the existing fixture finally path; the ownership helper validates containers only.


### 2026-12-07 — M2.3 controlled host resource intent

Manifest-bound static/JSON disposable launches persist a bounded write-once resource intent (project, profile, session, manifest SHA-256) beside the retained exact manifest before provisioning. Network and local volumes carry the same ownership labels as role containers; recovery cross-checks exact derived names and labels, refuses ambiguous storage before deleting roles, removes exact IDs/names without force-volume or prune, and verifies absence. JSON normal completion and interrupted recovery in both profiles clean storage before trusted verification/recovery; static normal/cancelled cleanup in finally. Legacy nonmanifest path unchanged. New focused TargetStaticRecovery and updated ApiJsonRecovery native gates pending; see HANDOFF.md for commands. Trust model: exclusive cooperative host, intact local files, responsive Docker; no automatic recovery, arbitrary external target, durable helper-container journal or atomic multi-resource cleanup. Docker volume identity is name-based. No schema migration or permission expansion. Owner defers remaining UX polish until final phase.


### 2026-12-07 — Consolidated M2.3 controlled supervisor and acceptance

Owner prior ApiJsonLaunch PASS: 8 checks / 78 pytest, 57.54s, artifact qaforge-m1-focus-16c3bd08, two pinned reads, kernel 16/3, exact role/storage cleanup and minimized result verification; exact HEAD not in log. New project-scoped Windows mutex coordinates cooperative static/JSON supervisors and explicit recovery across checkouts. Transient init/certificate/stage/firewall containers have exact names/ownership labels and participate in journal cleanup before storage. Standalone recovery requires explicit interrupted confirmation and exact disposable project, session, profile and digest; optional expired ledger transition only after resource absence, exact Compose API project/service/ID, canonical manifest decode and existing DB expiry checks. Shared CLI is trusted local only; no new execution permission. Native TargetHostRecovery simulates killed independent PowerShell supervisor with partial provisioned resources, validates exclusive lock, wrong digest, cleanup retry and unrelated volume preservation. Single Test-M2.3.ps1 executes 14 controlled stages with clean SHA, logs, result/evidence cross-check, exact project-prefixed/registered job absence after teardown and fail-fast summary; optional cold build and watchdog. On watchdog failure child termination does not prove Docker cleanup. Native acceptance pending. Full host/daemon/power loss, general production provisioning, per-call Docker responsiveness and real authorized staging pilot remain separate open gates. No public traffic or schema changes.


### 2026-12-07 — Controlled host hardening and provisioning review

New controlled host-hardening candidate after the owner accepted exact 6d6d5d4 (14 stages, 120 checks). bdb4b2c adds selected-journal reconciliation: Reconcile-M2ControlledRun.ps1 is read-only by default, derives exact project/session/profile/digest from the operator-selected intact journal, validates retained manifest and independent Docker ownership labels/names under the project mutex, and requires explicit -ConfirmInterrupted before deleting exact resources; optional -RecoverExpiredSession uses existing exact Compose API and expiry-only ledger transition. It can be called from a new PowerShell process after supervisor loss; no automatic recovery, daemon restart or power-loss acceptance. c4a79fd moves manifest broker supervision (fresh exact claim, bounded spawn child, terminal accounting, no direct transport) into reusable target_roles.py and adds operator-facing Invoke-M2ControlledRun.ps1 for fixed static/JSON disposable profiles, wrapping existing actual fixture runs and recording provenance/cleanup summaries. 321bc4d routes static/JSON topology Docker commands, staging stdin, terminal controls and reconciliation through a Windows native adapter with argument quoting, asynchronous pipe capture and monotonic timeout (ordinary calls 20s, readiness probes 5s, attached run/start/wait up to 120s). Timeout kills the client only; daemon action may remain in flight and cleanup is not proved. Output limit is checked after capture, not a hard in-memory cap. Image builds/outer Compose and legacy unrelated scripts still use existing watchdogs, not universal per-call deadlines. 5777a0d adds read-only static provisioning review bound to the exact fresh manifest and public firewall rule hash, role isolation/mount/credential requirements, explicit false kernel/image verification and external execution; no provisioning or route activation. Native tests exercise review with synthetic logical address only. The consolidated script now contains 15 stages (adds TargetLifecycle; TargetLifecycle and ApiTlsReports go through the operator command), expands TargetHostRecovery with stdout/stderr/exit, ASCII stdin, quoting, timeout and journal inspection/reconciliation controls, and adds blocked-stdin watchdog control. No DB schema/API permission expansion, persistent workspace changes or public target execution. Native acceptance pending on the exact new candidate; prior 14/14 result applies to 6d6d5d4 only. Run Test-M2.3.ps1 once (15 controlled stages); see HANDOFF.md for commands and limitations. No general production provisioning or external authorization is asserted.


### 2026-12-09 — Controlled dashboard lab dispatch

2026-12-09 — Controlled Northstar dashboard launch candidate. Explicit fixed-profile scoped request creates immutable one-use approval using existing schema-20 tables; two reserved .example identities cannot be configured/approved through ordinary external target endpoints. The existing Windows workspace dispatcher claims only these requests, coordinates with existing fixture jobs via host mutex, holds durable active marker before provisioning, uses unique disposable journal-owned resources and immutable lab worker image, private TLS certificate/hostname, internal-only kernel-filtered connector, network-none Chromium. Only trusted broker joins selected workspace storage network. Reports saved only after verified exact cleanup and only if revocation did not win the environment lock; no synthetic expected-status assertions in operator report import. UI Environments contains fixed-profile launch, polling history, request usage, cancel and Reports -> Static observations location. Queued cancellation revokes immediately, running cancellation publishes trusted terminal markers when host can prove it; other interruption/unknown outcome retains marker and blocks dispatch, explicitly restart from original checkout using Start-M1.ps1 -RecoverInterruptedLab after stopping old supervisor and ensuring Docker stable. Recovery verifies marker, scope, manifest and exact ownership; no broad deletion, no relaunch, no budget refund. Added native TargetLab gate extension: existing two isolated lab variants, actual browser queues clean/defective plus cancelled third in nondefault environment, external/ordinary approval isolation and idempotency controls, same local dispatcher processes two, synthetic retained pre-provision marker blocks dispatch and explicit recovery revokes without session, real persisted report dashboard and independent resource absence. Active cancellation/daemon restart/power loss not exercised by this gate. No migration or new fixed ports; general external provisioning, actual external pilot, independent production egress and M2.4 remain open. No assistant Windows/Docker execution; test expectations only. Run one focused suite TargetLab, not the entire 16-stage matrix.


### 2026-12-10 — Sealed manifest-bound kernel provisioning

2026-12-10 — Resume M2.3 after owner visual acceptance of Environments/topbar. Remote development base 0d69dd35051d495ea7d2f98e3067fcea9cd7e8e8 includes integrated prior UX and Environments changes; UX branch 11af87933edf9f751838a1fe21cfc6fb075dd52f is one commit ahead, topbar not merged. Owner asked continued development; no merge or changes to UX branch in this checkpoint. New actual sealed deployment slice: trusted host Invoke-M2SealedProvisioning.ps1 consumes arbitrary canonical static launch manifest and expected digest, checks live approval through exact disposable Compose API before/after, journals intent, resolves local immutable Linux amd64 worker ID, creates network-none holder and private plan/connector/ipc volumes, stages exact manifest once. New qaforge.target_sealed_runtime installs public-address TCP443 default-deny nftables rules in the held loopback-only namespace under only NET_ADMIN, a separate helper independently reads full live ruleset; target_kernel.py validates exact family/table, base hooks, priority, policies, ordered match operands, address set, port, conntrack states, counters and terminal verdicts; unexpected objects rejected. Verifies namespace identity, no non-loopback routes, privilege/mount configuration, no unprivileged nft access, exact ownership and verified cleanup. Retains digest-bound evidence and journal; unknown native outcome leaves journal for explicit reconciliation without restart. No cert/trust overrides, DNS lookups, network attachment, destination reads, session claims, reservations, broker/connector/browser startup, schema changes, new ports or external execution. Actual deployment of a sealed boundary, not a complete public launcher. Worker ID binding is not image provenance verification. Native TargetSealed gate uses two distinct approved synthetic .example origins and single/multiple public-address sets, actual nftables inspection in no-network holder, digest and revoked-approval negatives, independent resource absence and unchanged session ledger; includes unit rule-shape negatives and existing manifest/runtime tests. Added to future aggregate Test-M2.3.ps1 (17 stages). No Docker, pwsh or nft in assistant environment; direct git ls-remote failed DNS resolution, GitHub connector available. No native results claimed; kernel JSON representation compatibility remains to be demonstrated on actual Docker Desktop. No need to rerun unrelated UX or whole matrix for this increment. Full public provisioner, independent routed egress enforcement, active cancellation and host/daemon/power-loss acceptance still open.

### 2026-12-10 — Disconnected role integration

Owner native Windows Git Bash/PowerShell 5.1.26100.10248 and Docker Desktop Linux: exact `a18f42f84a026cdf259a84de0f17f051d9dc6571`, `Test-M1Focused.ps1 -Suite TargetSealed -Port 18084`, artifact `qaforge-m1-focus-72835a1b`: 17/17 script checks in 95.83s, 62/62 pytest in 0.17s. Syntax preflight 45 tracked files, fingerprint schemas 9–20, two real independently verified sealed kernel policies with distinct address sets; digest mismatch, revoked approval and unprivileged access denied, exact resource absence and retained journal inspection passed, no destination contact or durable session/reservation, disposable Compose teardown. Console evidence supplied, private artifacts not inspected. Native correction accepted; prior failures superseded. Owner pushed exact accepted commit to feature/m2-durable-admission. No full milestone acceptance, public execution, schema change or persistent workspace mutation.

New disconnected role integration extends the accepted sealed provisioner behind explicit -VerifyRoles. Starts exact journal-owned connector and broker with real Unix socket implementations and a separate browser IPC client in three UID-10001 zero-capability read-only-root containers; connector shares the verified loopback-only holder namespace, broker/browser each network none. Host independently inspects role identities, immutable image, network mode, mounts and access before start; no cert/trust/DB credentials or network attachment. The broker first sends one valid connector frame with a fixed transport refusal callback, then serves the real bridge with fixed reservation/liveness refusal callbacks. Browser probe uses the existing real IPC client for the exact manifest start URL; expected explicit protocol denial, not socket absence. Exact readiness/denial logs, distinct namespaces, immutable ownership, second full kernel policy inspection, unchanged session ledger and cleanup are checked. This is negative role integration, not real Chromium exploration or durable broker supervision, and no outbound transport may occur. New seven pure Python regression cases cover exact protocol-denial vs unavailable/success and refusal callbacks; no new dependencies or schema changes. Native gate extends TargetSealed for both existing variants with one added role check each; do not infer passing counts until run. Assistant cannot directly clone or run Docker/PowerShell here; native acceptance pending. Next: independently verify controlled routed egress then integrate actual durable broker/Chromium with explicit authorization, preserving closed-by-default behavior.

### 2026-12-10 — Independent full ruleset verification for controlled routed fixtures

Controlled routed egress increment: reuse the exact complete ruleset parser in the existing internal-only firewall, static Chromium and JSON TLS fixture topologies. Public verify_ruleset still requires validate_ipv4_answers; the private parser is called by test-only fixture code after private address validation and the expected upstream IP comes from Docker inspection, never from a public caller. Installer requires an empty complete ruleset, separate NET_ADMIN helper reads the whole namespace with exact family/table/chains/hooks/priority/rule operands/state/verdicts, independently compares holder namespace, retains raw kernel snapshots plus SHA-256 evidence before and after traffic; exact policy digest must match, accepted output packets must increase and denied output packets must increase by at least three. Positive socket baseline and existing TLS, durable admission, browser and cancellation assertions unchanged. No new routes, certificate exceptions, public execution, schema, credentials, fixed ports or persistent workspace mutation. Seven regression cases for the private fixture snapshot, including public IP, wrong IP, extra table, bad input/forward policy and namespace rejection; native focused TargetFirewall now also runs the kernel verifier tests. Native static/JSON success and interrupted branches are affected; no claim of acceptance until run. Next gate: one batch TargetFirewall, TargetLifecycle, ApiJsonLaunch; defer full matrix until the next milestone checkpoint. New standalone gate expects 3 script checks, exact Python counts to be observed. The general public launcher and independent real-destination egress remain blocked by missing authorized staging and further safety gates.

### Docker DNS NAT fixture correction

2026-12-10 — Owner diagnostic at 180e003b2238189270cd14a2332d7898dc85a792, artifact qaforge-m1-focus-ff4d36d9, namespace net:[4026533518], nft 1.1.3: initial full ruleset contains exactly IPv4 nat, OUTPUT priority -100 and POSTROUTING priority 100 (accept NAT base chains), DOCKER_OUTPUT/DOCKER_POSTROUTING, six loopback 127.0.0.11 DNS match/counter/jump or xt DNAT/SNAT rules, TCP/UDP 53 and observed dynamic source ports 41321/57306. This confirms cause of prior nonempty baseline failure; no firewall mutation or external target traffic by diagnostic. Candidate recognizes this exact visible shape (or empty NAT) only in backend/tests; rejects additional/malformed objects; public/sealed verifier remains unchanged. Installer verifies initial baseline, verifies full QAForge filter after install and requires unchanged NAT shape fingerprint; independent fixture inspections before/after traffic compare both policy and NAT fingerprints, retaining full raw snapshots and existing packet-counter checks. No rules deleted, no additional capabilities, no public routes. nft JSON xt targets omit internal translation parameters: the adapter checks visible shape/stability only, not those opaque parameters, and is restricted to internal test fixtures. Twelve new regression cases (one positive, eleven negatives); existing public rejection unchanged. Native correction pending; run only TargetFirewall first, then TargetLifecycle and ApiJsonLaunch chained if it passes. Expected 61 pytest for TargetFirewall, three script checks; no full M2.3 acceptance. Persistent workspace, schema and frontend untouched.

### Static broker manifest-bound reservation and terminal receipt

Static manifest broker increment: existing actual manifest broker now reserves and rechecks the current committed ordinal against the exact claimed static manifest SHA-256 inside the existing PostgreSQL lock transaction, rather than using legacy intent-only APIs. Existing legacy callers and JSON contracts remain unchanged; no schema migration. New reusable run_manifest_broker(plan) entrypoint supervises the same actual DB worker, reads the committed closed row without creating a claim, checks exact terminal outcome and returns a minimized receipt. Fixture wrapper consumes the receipt, preserves original exact count/terminal and duplicate claim checks; no new arbitrary CLI or route activation. Receipt is accounting evidence only, not host cleanup or authorization. Pure receipt regression cases cover identity/digest, count, reason and timestamps; native TargetLaunch control additionally checks alternate manifest same intent, missing/open receipt denial, closed-session reservation denial, denied out-of-scope reservation, current ordinal and exact nonmutating receipt. TargetLifecycleBatch exercises success, live cancellation and interrupted recovery in existing disposable topology. No native test result claimed for new candidate; no full milestone acceptance or real destination pilot. General external launcher still requires independent host topology/provenance and real authorized staging. Next run only TargetLaunch and TargetLifecycleBatch in one fail-fast chain; already accepted TargetFirewall and ApiJsonLaunch do not need immediate repetition.

### 2026-12-11 — Host independent static terminal receipt

Trusted host terminal receipt increment: `m2_target_launch receipt <digest>` reads only an existing exact closed static manifest row; no preflight requirement for historical expired or revoked sessions, no claim or ledger write, no new HTTP API. The host topology independently obtains a bounded minimized JSON receipt through the existing disposable API container after broker exit and before report import (completed), after live cancellation (cancelled), and after expired-session recovery (failed); validates exact field set, session, manifest, terminal reason and committed request count and retains static-terminal-receipt.json. Existing report import and kernel/cleanup controls remain mandatory. Operator lab revocation early-return branch is unchanged and does not claim a receipt. Native TargetLaunch exercises CLI missing/open/mismatched digest/alternate plan/noncanonical rejection and exact repeat receipt read without budget mutation. No new pytest cases or script check counts; existing assertions strengthened. No schema, frontend, capability, routing, or persistent workspace change. Candidate unexecuted in native Docker/PowerShell here. Next consolidated controlled M2.3 matrix at this single candidate (17 stages, syntax preflight, per-stage evidence and cleanup checks); no separate rerun of already accepted focused suites. Public pilot, production image provenance and general external provisioning remain blocked; full controlled matrix is not production acceptance.

### M2.4 controlled authentication/reset — 2026-12-11

2026-12-11 — M2.4 first functional synthetic authentication slice. Separate fixed non-forwarding HTTP auth origin qaforge-auth.invalid reuses BoundedFixtureServer, RequestRate, NavigationGate and isolated Chromium. Single generated ephemeral synthetic viewer per reset generation, exactly one login attempt, private HttpOnly SameSite=Strict session cookie (HTTP synthetic fixture only), exact login and mark POST bodies, protected account read, one controlled seed-record mutation, one trusted in-process reset rotates credential and invalidates session, old context rejected, fresh login observes restored seed. No arbitrary URL, secret input, network reset endpoint, real accounts, export of credentials/cookies/headers/screenshots/storage state or production auth. Browser returns minimized booleans/status/request count only, uses fresh contexts, JS disabled, exact main-frame navigation guard, no fallback, bounded 12 proxy admissions and 30s browser workflow. Existing demo, static target, DB, API, dispatcher and dashboard unchanged; no schema migration or new dependencies. New native AuthFixture focused gate runs four real HTTP tests plus one sandboxed Chromium end-to-end test under Docker network none. Actual native acceptance not yet executed. Next iterate on verified fixture before scoped secret-reference catalog and actual integration into workspace jobs. Public/general external launch and explicit staging authorization remain blocked. Accepted controlled M2.3 reference remains 1b6a2a7.

### Scoped synthetic identity selection — 2026-12-11

2026-12-11 — Owner native AuthFixture at exact d3b0a52bdd7ad58bd02c7dcb1006de27edf2b071: Docker Desktop Linux, Windows PowerShell, 5/5 pytest in 2.69s, 1 script check in 13.93s, artifact qaforge-m1-focus-bf0b65b9. Four real HTTP controls and sandboxed Chromium journey passed; supersedes assistant managed-browser blocker for the accepted revision. No full M2.4 acceptance.

M2.4 scoped auth selection increment: trusted local read-only PostgreSQL preparation from exact existing project/environment row, explicit confirm-synthetic and allowlisted fixture:reader or fixture:editor reference; immutable canonical SHA-256 plan with exact scope and bounded duration/action/request requirements. Editor refused for narrowed read-only environment; reader cannot mutate even with valid session at independent fixture boundary. Legacy standalone synthetic-viewer workflow retained for compatibility only; scoped reader/editor distinct. Scoped CLI accepts canonical plan bytes via bounded stdin, expected digest and exact host-selected project/environment; requires isolated UID10001, zero capabilities, no DB credentials, network-none browser preflight and sandbox. Fresh browser journeys target 8/10 requests, reset revokes session; reader observes unchanged seed and cannot see mutation control. Nonsecret plan and minimized receipt only. No raw secrets, auth state, arbitrary URL, new migration, persistent identity catalog, dashboard or dispatcher integration. Scope selection is per trusted host run, not persisted settings; plan is not a durable authorization or claim and is not an external permission token. The host must prepare against current DB and select exact digest; no independent worker DB check. New AuthEnvironment focused suite uses disposable DB and real narrowed environment, wrong/missing-scope denials, exact plan bytes and actual network-none scoped Chromium for both roles. Existing AuthFixture adds 2 HTTP and 13 pure cases (20 total), AuthEnvironment expects 20 pytest and 5 script checks. Existing M2.3 acceptance unchanged; native new candidate unexecuted.
