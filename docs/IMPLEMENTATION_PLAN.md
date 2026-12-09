# Implementation roadmap

Status: proposed. Start at M0; no milestone is complete until its acceptance checks have been executed and recorded. Dates and effort estimates are intentionally unspecified until a working baseline exists.

## Delivery strategy

Build vertical slices, not months of disconnected infrastructure. Each milestone delivers a runnable user workflow, a regression suite and a demonstration against a controlled target. Prefer a simple modular core and adapters to speculative abstractions. Keep the product LLM-free throughout.

### M0 — First autonomous run (CLI, isolated demo)

Goal: a user starts one authorized local run and receives a reproducible finding.

- Bootstrap Python package, locked dependencies, formatting/type checks, test runner and minimal CI.
- Build a controlled demo fixture with clean and defective modes and a forbidden-origin trap.
- Implement minimal typed scope policy, action/request checks, isolated Playwright context and enforced egress for the demo. No arbitrary external targets yet.
- Implement bounded BFS over safe links and semantic states, record transition graph and evidence.
- Detect a broken first-party link or deterministic server/JS fault using an explicit oracle; replay twice from clean state; produce JSON finding and sanitized screenshot or honest omission.
- Expose a CLI entry point and document exact launch commands.

Acceptance: one documented command or short command sequence starts the demo and runs the robot; at least one seeded defect is detected and reproduced, clean control yields no confirmed findings for that oracle, scope trap is never contacted, bounds and cancellation work. No LLM credentials, no fake outputs. CI or local evidence is recorded. Stop here for first user review.

### M1 — Local MVP dashboard and durable runs

Goal: Start → observe → findings → replay from UI.

- Add PostgreSQL repositories/migrations, Redis/Celery transport, durable run lifecycle, leases, event sequence and recovery.
- FastAPI versioned API, local auth, project and scope configuration, cancellation and artifact access.
- React/Vite dashboard with real live activity, graph, findings, evidence and budget controls. Reconnect using event replay.
- Add deterministic form test generator: field constraints, empty/invalid/valid values, boundary and equivalence cases; explicit test-only write allowlist and reset.
- Complete demo's three seeded oracle types; export Playwright TypeScript regression from typed actions, verify exported test on demo.
- Compose setup; end-to-end and security checks.

Acceptance: all MVP gates from REQUIREMENTS.md and VALIDATION_PLAN.md, including refresh persistence, zero confirmed clean defects, no unauthorized writes, sanitized evidence, replay/export, resource cleanup and offline model independence. Release candidate v0.1 only after gates pass. User reviews real UI, not screenshots of mock data.

### M2 — Real authorized web applications and regression engine

Goal: continuously test a scoped staging app.

- Harden egress for external authorized targets; pass redirect, DNS, IPv6, subresource, WebSocket and private address controls before enabling external runs.
- Add approved authentication setup/test identities, isolated data/reset adapters and safe failure handling.
- Support SPA state changes, modal and pagination exploration, strict stable locators, bounded pairwise data generation.
- Import OpenAPI contracts; generate schema-based requests within approved routes/methods, never unbounded probing.
- Support saved regression suites, build identifiers, approved/versioned baselines, historical finding occurrence tracking.
- Add explicit business assertions and invariants, safe export, replay divergence diagnostics.

Acceptance: authorized staging fixture (or maintainer-authorized target) with configured scope and credentials; reproduce known failures and clean controls, no secret leaks, no unauthorized requests/actions, detect seeded regression between two builds. Record actual target evidence separately from fixtures.

### M3 — Continuous QA and integrations

Goal: robot autonomously executes scheduled bounded runs and reports new regressions.

- Schedule and CI-triggered runs, idempotency, concurrency quotas and no overlapping run by default.
- Risk-weighted frontier from historical coverage, failures, changes and cost; explain priorities and compare with BFS.
- Accessibility rules (evaluate an appropriate licensed engine), stable visual baselines with deterministic viewport/fonts/masks and manual approval.
- Optional GitHub, Jira and Azure DevOps issue outbox with redaction, deduplication and dry-run preview; disabled by default.
- CI exit codes and JSON/JUnit-style reporting; review false positives, flake rates and runtime costs.

Acceptance: scheduled regression detects an injected change without manual action, clean subsequent build resolves finding appropriately, duplicate issue not published, unauthorized integration never contacted, all budgets and pause/cancel respected. Benchmark on controlled reference environment.

### M4 — Production readiness and scaling

Goal: reliable multi-project deployment; SaaS only if requested.

- Worker scaling, queue backpressure, observability, backup/restore and retention.
- Browser matrix, explicit selector repair suggestions with semantic replay verification.
- Authentication/RBAC, TLS, tenant isolation, quotas, secrets manager, hardened worker isolation and security review.
- Installation/upgrade docs, dependency/license audit, release builds and reproducible acceptance suite.

Acceptance: load and security tests with measured limits, zero cross-project access, recovery from worker loss and database restore, no duplicate side effects, documented operational runbook. Do not expose public SaaS until these gates pass.

## Definition of done for every milestone

1. Implement a runnable slice and relevant positive/negative controls.
2. Run focused tests plus full relevant regression suite. Record exact commands and observed results.
3. Demonstrate user workflow on a controlled fixture and record limits, skips and known failures.
4. Update PROGRESS.md with evidence level and remaining work; never mark planned work complete.
5. Produce concise handoff and a local commit. Do not push/publish without explicit authorization.

## Scope and priorities

M0/M1 are the immediate scope. No LLM integration, self-rewriting agents, generic plugin marketplace, Kubernetes, public SaaS or elaborate microservices before MVP. Do not create empty packages for future modules. Build the first functioning robot before optimizing exploration heuristics. When a milestone depends on real target access or approval, stop that branch, document the blocker and continue only independently useful work within the agreed milestone.

See ARCHITECTURE.md, REQUIREMENTS.md, SECURITY.md and VALIDATION_PLAN.md for normative details.

## Current product structure and M2 development sequence — 2026-12-05

Owner requested completing M1 and continuing M2, batching local tests for the next session. M1 remains open until the recorded gates and architecture/product decisions are satisfied. M2 development is isolated on feature/m2-environments, based on the M1 branch, not merged or released. External targets remain disabled. No historical safety requirement is waived.

| Slice | Intended workflow | Current status |
| --- | --- | --- |
| M2.1 | Project -> Environment -> run, immutable scope/defaults, history filters, migration and backups | Implemented for synthetic fixture; focused Environments/Backup and full development regression passed |
| M2.2 | Project/environment intelligence: consolidated finding occurrences and accumulated graph | Recent 50 completed reports implemented; five pure controls and focused Environments UI/API acceptance passed; Dashboard focused and full development regression passed; lifetime persistence and resolution not implemented |
| M2.3 | External target authorization and independently enforced egress | Offline canonical scope and IPv4 preflight implemented; independent egress/authorization still release-blocking |
| M2.4 | Approved authentication, secret references, reset adapters, generic SPA and safe generated actions | Planned; depends on safety controls |
| M2.5 | Versioned build identity, test library, saved suites, regression execution, baselines and persistent finding lifecycle | Planned |
| M2.6 | OpenAPI contract import and constrained API testing, business assertions | Planned |
| M2.7 | Verified cross-environment and cross-build comparison, coverage and reporting | Planned |
| M3 | Scheduled bounded runs, accessibility, visual testing, integrations and reporting | Planned |
| M4 | Multi-worker operation, isolation, operational and production readiness | Planned |

Product navigation target: Workspace (Overview, Projects, Test runs); Exploration (State explorer, Findings); Test automation (Test library/suites, Regressions, API testing, later Visual testing and Accessibility); Automation (Schedules, Integrations); Management (Reports, Settings). Only functional destinations appear in the sidebar. Project and Environment selectors define the browsing context; All environments is a read-only aggregate selection, not an execution target. Projects manage the application and its fixture environments; Test runs owns individual execution, activity, report, replay/export and evidence. Independent Exploration owns cross-run intelligence, not another source-run detail screen. Reports currently owns individual authenticated JSON downloads; future aggregate/format exports are separate increments. This grouping refines the original design, not an assertion that all modules exist.

M2.1/M2.2 gate: default environment migration must preserve genuine historical row content/digests and evidence, reject cross-project association and scope widening, prove real scoped runs and replay, keep backup/restore coverage, and display correct scoped histories. Aggregation must preserve source provenance and variants, deduplicate deterministic fingerprints, never infer resolution from absence, and never synthesize executable paths from graph unions. Finish local/independent gate review before enabling external targets. No automatic external target access is authorized by names, URLs or this roadmap.


UI detection refinement: introduce deterministic UI anomaly candidates during M2 exploration (initial bounded static synthetic probe implemented; integration pending). M3 remains the full responsive/browser matrix, visual baseline approval/diff and accessibility workflow. A geometric candidate is not a confirmed defect; preserve observed context and independently reproduce under an applicable approved contract. Findings consolidation must not conflate visual differences with functional failures.


## Maintainer focused M2 TargetPolicy and UIProbe acceptance — 2026-12-05

Owner supplied Windows/Docker Desktop logs on feature/m2-environments after git pull (already up to date; exact tested SHA not printed). TargetPolicy: 51 pytest passed in 0.05s, focused script 1 check passed in 4.94s, artifacts qaforge-m1-focus-b76733b7. UIProbe: 17 pytest passed in 1.61s, focused script 1 check passed in 5.92s, artifacts qaforge-m1-focus-4b9160cf. Both used the restricted network-none worker command, and UI probe includes Chromium with sandbox enabled in the controlled static test. Cached dependency layers; not cold builds. Owner-reported focused fixture evidence establishes offline policy controls and synthetic UI probe acceptance on the reference host, not actual external authorization/egress, integrated UI findings, full M2 acceptance or release. validation-evidence.json not supplied. Next: disposable Environments (migration, scoped history, live fixture jobs and project intelligence), Backup and Dashboard gates. Do not start the persistent workspace on schema 10 until migration/backup gates and verified pre-upgrade backup. No runtime changes in this checkpoint.


## Maintainer focused Environments acceptance — 2026-12-05

Owner supplied full reference-host Windows/Docker Desktop log after fast-forward 05fc03a..8842d15 on feature/m2-environments. Focused Environments: 16 script checks passed in 69.44s; real Chromium test 1 passed in 2.32s. Artifact folder qaforge-m1-focus-1da52eae. Worker dependency build cached; frontend npm ci and TypeScript/Vite production build succeeded. PowerShell 5.1.26100.10068 fingerprint parser passed for schemas 9 and 10. Default form-enabled job 33b8ef2a-f4cb-4331-9de3-77f30ab7306e and narrower navigation-only job ef21c114-91cd-4bf4-854a-dad6673a4c01 completed and evidence verified/stored. Immutable/idempotent environment creation, scope widening rejection, cross-project filtering/enqueue and cross-environment replay rejection, independent budgets/history, real clean replay d6b4ad15-4414-41f5-91f0-c9f5b365f257 inherited source environment and returned not_observed. Recreated services retained report digest and environment association. Schema 9->10 genuine-history migration in separate temporary database passed, preserving jobs/reports/events/activity/evidence and rejecting cross-project FK. Real environment dashboard management, filtered history and consolidated insights control passed. Disposable Compose containers, networks and volume removed. This is I-level owner-reported focused fixture acceptance, not full M2 or external-target approval; validation-evidence.json not supplied. Next: focused Backup and Dashboard; then full development-branch regression. Persistent workspace upgrade remains blocked pending verified pre-upgrade backup and disposable gates. No runtime changes in this checkpoint.


## Maintainer focused Backup and Dashboard acceptance — 2026-12-05

Owner supplied reference-host Windows/Docker Desktop logs after fast-forward 8842d15..f3f7c6f on feature/m2-environments. Backup: 11 script checks passed in 41.44s; artifacts qaforge-m1-focus-b4cce5ad. Real completed form-enabled defective run 3ef81609-9af3-4291-8e7a-b059dbebc868 with stored evidence. Backup refused running API, verified archive SHA-256, included all eight schema-10 tables, restored transactionally into fresh isolated PostgreSQL with exact matching row fingerprints including report JSON and PNG bytes, rejected corrupt archive before restoration, left source unchanged, restarted original API with report/job intact. Disposable resources removed. Dashboard: 5 script checks passed in 40.65s; Chromium 1 passed in 2.85s; artifacts qaforge-m1-focus-faec1ba9. Real defective and clean form jobs 2f349f97-606b-4543-9fa1-6541f35ed6ac and 89e5ac19-edb0-4f94-a597-0e4b3e1a8b69 completed and evidence verified/stored; sidebar workspace control passed; disposable resources removed. Both passed v9/v10 fingerprint parser on PowerShell 5.1.26100.10068. Cached builds, not cold builds. All five focused M2 development suites now passed, plus prior full M1 rerun. These are owner-reported I-level fixture controls, not full M2 acceptance or external target permission. Actual validation-evidence.json and backup manifest/verification files were not supplied. Next: full development-branch regression (expected 287 script checks / 171 pytest cases), then verified pre-upgrade backup of quiescent persistent M1 workspace before starting schema 10. Separate historical v9 archive restore on M2 and persistent upgrade remain unverified. No runtime changes, merge, release or change in external-target policy.


## Maintainer full M2 development-branch regression — 2026-12-05

Owner supplied complete Windows/Docker Desktop log after fast-forward f3f7c6f..f22d997. `M2 environment regression (includes M1): 287 checks passed.` Artifacts qaforge-m1-test-fc76205b. Observed pytest counts: 108+13+14+1+4+1+5+8+9+5+2+1 = 171 passed; no pytest failures reported. Cached builds, not a cold build. One-second cooperative deadline EPIPE=False, worker report available. Controlled cyclic fixture 13 states/28 transitions (84/83 actions/requests clean, 92/91 defective). Three-run resource profile: peak cgroup memory 216399872 bytes, 2 GiB limit, failcnt delta zero, 51130 artifact bytes; not general scaling evidence. Real live Chromium cancellation and container removal acknowledged in 1.585s; dispatcher-loss recovery passed, orphan removed, interrupted job quarantined. Form, replay, generated exports, project/environment policy, consolidated UI, v9->10 genuine-history migration, retention and schema-10 eight-table backup/restore passed. Expected negative controls rejected. Two final cleanup diagnostics report already absent environment-job containers; disposable Compose services, volume and networks removed. Cleanup diagnostic noise remains to improve separately; no rerun of suite requested solely for this. This is I-level reference-host fixture regression for current M2 slices, not full M2 roadmap completion, external authorization or independent release evidence. validation-evidence.json was not provided. Next: quiesce persistent local workspace, create and verify schema-9 backup with compatible existing PostgreSQL image using schema-aware M2 scripts, preserve local config/host artifacts privately, and review result before starting M2 on that volume. No merge/tag/release or external execution authorized. M1 remaining technical and formal decisions unchanged.


M2.3 refinement: approval contract, serialized request reservation and inactive pinned HTTPS adapter implemented with 65 passing offline unit controls. Trusted persistent issuance/revocation, DNS/TLS integration, independent browser egress isolation, whole-run deadlines and resource bounds remain blocking. No external runtime activation.


M2.3 follow-up: six real loopback TLS/HTTP controls and thirteen bounded child lifecycle controls passed locally; no external routing or runtime integration. Next: durable trusted authorization and per-environment target configuration, separate gateway network enforcement and whole-run execution binding; do not expose an external-run option until integration gates pass.


M2.3 persistent configuration: schema-11 development isolated on feature/m2-target-config. Projects supports saving a scoped draft, explicit approval and revocation. Model tests passed; API/Chromium, migration and backup acceptance pending. Gateway/worker independent egress, durable execution binding, DNS and whole-run deadline remain blocking. No external runtime activation.


## M2.3 owner UX feedback — 2026-12-05

Owner screenshot of schema-10 Projects showed all create forms permanently visible and asked to nest Environments under Projects in sidebar, open creation on demand, and locate each environment URL. Commit d9c17e6 on schema-11 feature/m2-target-config separates Projects (project list, current project policy, Manage environments, + New project) and Environments (indented permanent child navigation item, scoped list, selected environment, + New environment, external target records). Creation forms show only on explicit action, with Cancel and hide on successful save, independent project creation vs run budget, existing idempotency guards retained. Target UI uses + Configure URL and Base URL (HTTPS origin), scoped to concrete environment, no default real URL, preserves separate explicit approval and disabled execution. Follow-up moves open forms to top of grid and labels current fixture origin distinctly; new environments configure target URLs after creation (not one atomic create request). Multiple immutable target proposals may exist per environment; no runtime-active external URL yet. Updated dashboard, environment, target and workspace Chromium acceptance for new navigation, hidden forms, cancellation, scope changes and eight menu destinations; TargetReadiness already exercises environment and target controls including project form visibility/cancel. No schema/API/runtime changes in this UX checkpoint; no actual frontend build or browser tests executed by agent. TargetReadiness expected 26 checks / 160 pytest unchanged; run in separate worktree as previously documented, refreshing its detached checkout if created before this change. Full dashboard and full regression still pending. No persistent upgrade or external execution authorized.


M2.3: schema-11 persistent config focused acceptance passed at 015ad95/864e7d5. New inactive static IPC bridge: 20 local controls passed; separate-container network-none browser/internal-only broker acceptance prepared, not run. External execution remains blocked on reference acceptance, durable session binding and independently restricted real transport. Persistent schema-11 owner upgrade not confirmed.


M2.3 durable admission: feature/m2-durable-admission implements schema-12 trusted one-session-per-approval ledger and reservation/transport composition. 60 pure controls passed. Reference TargetReadiness (27 checks / 220 pytest expected) pending; no external execution. Next independently restricted broker/upstream transport, integrated deadline/cancellation and authorized static exploration.


M2.3 durable admission owner TargetReadiness passed 27 checks / 220 pytest at a622d2a. Next static pipeline and deterministic explorer implemented with 44 locally passing tests; TargetPipeline expected 4 checks / 45 pytest on separate disposable host. Next after acceptance: production restricted resolver/egress, live-run lifecycle, explicit authorized static target, and then richer dynamic app testing. External execution still disabled.


M2.3 owner TargetPipeline passed at c90d7c0 (4 checks / 45 pytest). Reviewed IPv4 resolver and egress binding implemented; 27 local tests passed, composed and native NSS TargetEgress pending (2 checks / 38 pytest expected). Remaining gate: independent OS egress and trusted provisioning, then external run lifecycle and report ingestion; no public execution enabled.


M2.3 owner TargetEgress passed 38 pytest / 2 checks. Dedicated default-deny kernel firewall renderer implemented (17 local pytest passed); native TargetFirewall gate prepared. Next separate trusted transport connector, launch binding, supervised integration and report ingestion. No external execution enabled.


M2.3 owner TargetFirewall passed 17 pytest / 2 checks with actual kernel accept/drop counters. Private connector protocol and bound control-plane composition implemented; 23 local controls passed. TargetConnector expected 61 pytest / 1 check, pending. Next combined independently restricted connector launch, trusted binding lifecycle and report ingestion; no external execution enabled.


M2.3 TargetConnector owner acceptance passed 61 pytest / 1 check. Combined TargetTopology fixture prepared; next verify one complete kernel-restricted split run before production provisioning, authorized real target and report/UI integration. No schema or live execution change.


M2.3 TargetTopology owner passed 3 checks / 1 Chromium pytest, actual kernel counters 16 accepted / 3 denied. Schema-13 controlled observation report persistence and scoped read API implemented, 20 pure tests passed. TargetReports expects 7 checks / 21 pytest, pending. Next dashboard view, production launch and authorized real target.


M2.3 owner TargetReports passed 7 checks / 21 pytest with actual nonempty schema-13 archive restore. Reports workspace static observations view implemented. TargetReportUI expected 5 checks / 2 Chromium pytest, pending. Next production launch/lifecycle and explicitly authorized external target, still disabled.


M2.3 owner TargetReportUI passed 5 checks. Trusted manifest preparation/check and atomic claim implemented, 27 pure tests passed. TargetLaunch expects 4 checks / 27 pytest plus real DB controls, pending. Next actual host provisioning/lifecycle from verified manifest, approved public run and report ingestion. Schema unchanged.


M2.3 owner TargetLaunch passed 4 checks / 27 pytest. Manifest-driven controlled provisioning and reusable static Chromium worker implemented; 6 new file tests passed (33 including existing launch tests). TargetProvision expects 6 checks / 6 pytest plus standalone Chromium and native topology/import controls. General production launch, cancellation/lifecycle and explicitly authorized live target still pending.

M2.3 owner TargetProvision passed 6 focused checks / 6 pytest (44.12s). Trusted host terminal control now implemented in controlled manifest broker; 14 local tests passed. TargetLifecycle expected 7 checks / 38 pytest, pending. Next general connector and host lifecycle, native cancellation/cleanup/recovery and explicit live target authorization; no public execution, new migration or release.

### 2026-12-06 batched M2 development checkpoint

Previous TargetLifecycle accepted by owner (7 checks / 38 pytest). Controlled cancellation/recovery, shared roles and durable manifest binding implemented, native acceptance pending. Partial M2.6 offline contract preview and M2.7 same-environment compatible report comparison implemented independently; actual contract execution and broader regression remain pending. M2.4 and M2.5 remain open. Next run TargetLifecycleBatch, then address failures and production lifecycle/egress gates before any authorized staging execution. M2 is not complete.

### 2026-12-06 owner batch acceptance and M2.5 start

Owner reported TargetLifecycleBatch PASS on Windows/Docker: 78 pytest in 0.82s, 2 Chromium UI pytest in 3.01s, 30 script checks in 171.63s; artifact qaforge-m1-focus-7e3bf78d. Genuine controlled success, cancellation after one approved read, interruption/expiry recovery, independent kernel counters, exact manifest binding, clean/defective comparison, offline OpenAPI UI, genuine fixture migration 9–14, schema-14 backup/restore and API recreation. Exact tested HEAD and validation-evidence.json not supplied; this is owner-reported integration evidence, not full milestone acceptance or permission to contact public targets.

M2.5 first vertical slice: persistent Test library under TEST AUTOMATION, schema 15. Discover replayable confirmed navigation/form cases in latest 50 scoped reports; explicitly save up to 100 immutable case references per environment. Source report SHA-256 and derived replay plan SHA-256 are verified on save/list/export/replay. Composite database FK enforces exact source scope. Save is idempotent by source identity. Exports reuse existing safe TypeScript exporters, and single-case replays reuse the existing bounded dispatcher/idempotency and environment limits. No script upload, new network permission, suite execution, editing/deleting, baseline or build identity yet. Next run TestLibrary; then implement immutable suites, atomic bounded execution and build-aware regression history. M2.3 external authorization and general host lifecycle still block real targets; M2.4 and constrained real API execution not implemented.

### 2026-12-06 Test suites development

Owner reported TestLibrary PASS: 13 script checks in 79.39s after frontend scope-key fix 59ee197. Full output, exact HEAD and separate pytest timings not supplied; this accepts the focused gate, not full M1/M2. Its script covers real navigation/form replays, export, UI, scope, schema-15 migration and nonempty restore.

M2.5 immutable Test suites: ordered 1–10 saved test IDs per suite, up to 20 suites per environment, explicit clean/defective fixture mode, scoped composite FKs for membership and job identity. A suite launch is a single transaction under the existing queue advisory lock, using the existing validated enqueue implementation and rechecking saved provenance. Queue capacity and any invalid member abort the entire group. Retried create/launch keys preserve exact identities. Group history presents each job and aggregates actual replay evidence as queued/in_progress/terminal with not_observed/reproduced/incomplete outcome. Failed/cancelled/inconclusive members prevent an all-clear. No new external action authority, custom scripts, suite editing/deletion, suite-wide cancel, scheduling or build identity. Next focused TestSuites gate, then build-aware regressions and remaining M2 controls. No M2 closure claim.

### 2026-12-06 TestSuites acceptance and Regressions development

Owner reported TestSuites PASS: 23 pure pytest in 0.03s, 1 native Chromium pytest in 2.73s, 13 script checks in 82.15s, artifact qaforge-m1-focus-bdccd34c. Genuine clean navigation and form replays not_observed, defective form reproduced, one queued cancellation yields incomplete group, atomic capacity rollback, schema 9–16 migration and nonempty restore with exact group/job identities. Exact tested HEAD not included in output; focused gate accepted as owner evidence, not full M1/M2.

M2.5 Regressions: optional operator-supplied ASCII build_ref on fixture suite runs, one immutable baseline per suite chosen explicitly from fully observed terminal labelled runs, scoped comparison against terminal labelled candidates, including incomplete ones. Comparison requires same ordered test membership, source report/plan hashes and execution budgets, and rechecks saved provenance and actual persisted job plan digest. Newly reproduced, no longer observed, unchanged and incomparable are distinct; failed/cancelled/diverged cases cannot establish absence. Old runs stay unlabelled. Build labels are not attested build identities; results compare synthetic fixture modes only, not real versions or proof of a fix. No baseline replacement, cross-environment comparison, real target execution or new worker authority. Next focused TestRegressions gate. M2 remains open.

### 2026-12-06 Regressions acceptance and API status checks

Owner reported TestRegressions PASS: 30 pure pytest in 0.03s, 1 native Chromium pytest in 2.48s, 9 script checks in 87.54s; artifact qaforge-m1-focus-29945e3f. Both clean member replays not_observed, both defective reproduced, cancelled control, scoped immutable baseline and responsive UI, historical migration to schema 17, nonempty backup/restore and API recreation passed. Exact tested HEAD not in output; focused gate accepted as owner evidence, not full M1/M2.

M2.6 API testing first vertical slice: read-only OpenAPI GET status assertions against existing manifest-bound completed controlled static observations. Uses the existing bounded JSON preview, exact scope and canonical report digest/structure check. Distinguishes declared, undeclared and unverified statuses; skipped operations counted without exposing excluded strings. No new target connection, no contract persistence, no arbitrary executable input. A declared 404 is not a healthy response and an unvisited path cannot pass. Response is bound to session, target, policy, manifest, report and exact raw contract SHA-256. This checks observed HTML document statuses (currently 200/404/500), not live JSON API calls or response schemas. UI appears in Test automation; requires a saved observation in a specific environment. Schema stays 17. Next focused ApiStatusContracts gate. M2 remains open; actual controlled JSON API execution still required.

### 2026-12-06 ApiStatusContracts acceptance and JSON executor increment

Owner reported ApiStatusContracts PASS: 19 pure pytest in 0.07s, 1 native Chromium pytest in 1.89s, 10 script checks in 65.89s, artifact qaforge-m1-focus-0302ce6f. Genuine two pinned TLS reads, persisted manifest binding and minimized report, scoped OpenAPI status assertions and unchanged durable ledger verified. Exact tested HEAD not included; focused gate accepted as owner evidence, not full M1/M2.

M2.6 standalone synthetic JSON contract runner: exact fixed logical origin http://qaforge-api.invalid and three fixed GET paths, actual HTTP to an ephemeral IPv4 loopback server without forwarding, caller-selected clean/defective fixtures, bounded 16 KiB raw contract and response, one request per declared path (up to three), no retries. Strict explicit OpenAPI 3.1.0 subset, exact response statuses, application/json, shallow object required fields, boolean/integer/string/null types, scalar const and additionalProperties boolean; unsupported input rejected rather than ignored. Report includes only fixed paths, HTTP status, assertion outcome, mode, exact contract hash and admission counters, never response values. Clean fixture matches three assertions; defective fixture has constant mismatch, scalar type mismatch and undeclared 503. Completion and all_matched are separate; CLI exit 0 means execution complete, not assertions passed. Existing API/web/dispatcher and schema 17 unchanged. No general OpenAPI validator, arbitrary URLs, external DNS/egress, live API route or durable job persistence yet. Next focused ApiJsonContracts gate, then durable dispatcher integration. M2 remains open.

### 2026-12-06 standalone JSON acceptance and durable API jobs

Owner reported ApiJsonContracts PASS: 25 pytest in 0.27s, 1 script check in 5.88s; artifact qaforge-m1-focus-6905bcab. This accepts the isolated runtime gate for the standalone synthetic JSON executor. Exact tested HEAD not included; not full M1/M2 acceptance.

M2.6 durable fixed JSON jobs: schema 18 extends fixture_jobs with job_kind (historical browser default), fixed contract digest, minimized API result and result digest. Existing global queue capacity, advisory lock, host mutex, claim/lease, start authorization, cancellation, verified container removal, stale lease recovery and terminal event protocol are shared. API job uses the immutable code-defined fixture-json-v1 preset (three exact synthetic loopback GETs), explicit clean/defective mode, fixed 3 actions/requests, 1 state slot and 5-second supervised deadline; environment defaults must accommodate the fixed budget. Worker runs under existing isolated Docker settings, without browser, external network, DB credentials or raw response persistence. Trusted completion validates exact report schema, source, mode, digest, member order, HTTP statuses, assertion classification, counts and transport audit. Completed means execution finished, not all assertions matched. Invalid completed report fails closed; cancelled or failed jobs have no completed result. New scoped API route queues/lists fixed JSON jobs with shared idempotency keys. API testing launches and lists jobs; Test runs exposes JSON-specific results and lifecycle, not browser activity. No user-supplied contracts or URLs in this durable path, no new network permission or public targets. The existing offline OpenAPI status checker and standalone bounded contract parser remain available. Next focused ApiJsonJobs gate. M2 remains open.

### 2026-12-06 durable JSON acceptance and reusable contracts

Owner reported ApiJsonJobs PASS: 45 focused Python tests in 1.30s, queue Chromium test in 2.15s, persisted result Chromium test in 1.85s, 13 script checks in 78.01s, artifact qaforge-m1-focus-a78499ef. Genuine browser source and clean/defective fixed JSON jobs, queued cancellation, exact digests, schema 9–18 migration, nonempty backup/restore and API recreation verified. This is focused owner evidence, not full M1/M2 acceptance.

M2.6 reusable synthetic contracts: schema 19 adds fixture_api_contracts and a nullable job foreign key bound to exact project, environment and contract SHA-256. Per-environment immutable catalog capped at 30; unique case-insensitive name and canonical content digest; same exact name/content save idempotent, conflicts refused. The existing bounded OpenAPI 3.1 subset is retained (up to 16 KiB, one to three exact synthetic loopback GETs only), descriptive info/description discarded, required list sorted and optional additionalProperties normalized before canonical hashing. Supported assertion values remain operator supplied; no credentials or real customer data are appropriate. API testing can paste/save/select a contract and enqueue either saved or original built-in preset. Dispatcher obtains the exact bytes from the trusted claim, verifies SHA-256, copies via a temporary host file into the inert isolated container, deletes the host temporary file in finally, and rechecks authorization before start. A hard host loss during staging may leave that non-secret synthetic temp file for operator cleanup. No contract bytes in worker argv or public list/result responses; worker independently checks canonical bytes and digest, runs a private supervised copy, and completion validates operation membership, counts, status classifications and exact stored contract digest. Existing queue, budget ceilings, cancellation, recovery and browser flow unchanged. Synthetic-only; no external URLs or network permissions added, no edits/deletes, no general JSON Schema validation or arbitrary live API testing. Next focused ApiSavedContracts gate. M2 remains open.

### 2026-12-06 saved contract acceptance and scalar assertions

Owner ApiSavedContracts PASS at exact HEAD 229ce33: 58 Python tests in 2.35s and two native Chromium cases in 3.46s and 2.26s; 11 script checks in 303.37s; artifact qaforge-m1-focus-ca5303ff. Native frontend build, canonical save and scoped refusal, queued cancellation, actual saved health contract clean value_mismatch and defective matched (one GET each), built-in clean 3 matched, exact result hashes, schema 9–19 historical migration including built-in API result, nonempty backup-v11 restore and API recreation all verified. Not full M1/M2 acceptance.

M2.6 bounded scalar assertion extension: existing synthetic OpenAPI 3.1 subset now accepts integer minimum/maximum/exclusiveMinimum/exclusiveMaximum (integer bounds within ±10^12), string minLength/maxLength (0–256 Unicode code points), and homogeneous unique scalar enum of 1–16 members. Boolean is not integer. Rules with unknown keywords, invalid types, contradictory integer/string ranges, unsatisfiable const or enum intersection are rejected; regex, arbitrary expressions, decimals, nested schemas and full JSON Schema remain unsupported. Existing type/required/additionalProperties structural checks precede value checks. New rule violations map to existing value_mismatch classification, and prior contracts/results keep canonical bytes, digest and shape. Enum order is retained in canonical bytes. No change to fixture paths, host dispatcher, UI, DB schema 19 or external authorization. Next controlled TLS JSON transport remains a separate increment.

### 2026-12-06 scalar gate and controlled JSON TLS prototype

Owner ApiScalarAssertions PASS: 106 Python tests in 3.38s, one focused script check in 18.21s, artifact qaforge-m1-focus-f719480a. Exact HEAD not included in output; accepted as focused owner evidence, not full M1/M2 acceptance.

M2.6 controlled JSON TLS prototype: ConnectorPlan retains the original HTML digest and default behavior; optional JSON binding switches the digest domain to connector-json-v1 and requires the separate JsonDocument type. Transport accepts exactly application/json, one unambiguous bounded Content-Length, identity encoding and nonredirect final HTTP status; body cap 16 KiB, explicit Accept header, no cookies/credentials/redirects/retries. A distinct immutable JsonProbePlan binds a canonical synthetic contract to the exact session, project, environment, policy, egress, budget and contract digest. It accepts only the existing controlled example.com fixture logical origin and 1.1.1.1 logical address with the exact synthetic contract path allowlist and matching total attempt cap. These public-looking values are test identities, mapped to loopback only by the test child; never authorize real traffic to them. observe_json uses trusted reserve and still_valid callbacks around the private connector exchange, checks the absolute IPC deadline, and returns only minimized status/outcome and plan/contract digests. No body/header persistence or release to browser. This is a one-read primitive with a bounded total ordinal stream; it does not yet orchestrate one read per contract operation, claim a persistent JSON-specific manifest, run under a dedicated kernel firewall, or expose a CLI/UI/API route. No external execution enabled. Static manifest is not a JSON launch authorization.

### 2026-12-06 JSON transport acceptance and controlled launch

Owner ApiTlsTransport PASS: 75 pytest in 5.68s, one focused script check in 20.42s, artifact qaforge-m1-focus-f753e75f. Exact HEAD not included in the pasted output. This accepts the isolated runtime JSON transport and prior HTML connector regression controls, not the independent firewall topology, durable JSON admission or full M2.

M2.6 controlled JSON launch increment: distinct canonical controlled-json-launch-v1 manifest with preparation/expiry, exact canonical contract, scoped session/approval and egress binding, fixed fixture-only origin/address, budget and contract digest. The JSON connector profile is bound to the complete launch manifest hash, not the untimed probe hash. Trusted preparation/check are nonmutating; atomic fresh JSON claim reuses target_read_sessions.launch_manifest_sha256 and the existing advisory/environment/target/session locks, no schema migration. Dedicated reserve_json/still_valid_json enforce the exact claimed manifest, next canonical contract member and committed ordinal; duplicate/out-of-order requests and revoked/closed sessions fail closed. Existing generic internal ledger functions remain trusted legacy interfaces and are not an untrusted authorization boundary; the JSON harness exclusively uses the dedicated functions. No general launcher or public API added. The batch observes exactly one GET per contract member or fails without a completed batch, returning minimized status/outcome and digests only. The disposable native harness provisions a private internal TLS fixture network and separate DB-only broker, applies nftables before starting the connector, verifies positive canary baseline and blocked canary packets, stages the plan once read-only, executes two real TLS GETs and validates host-observed exit/cleanup and committed reservations. Native PG controls include nonmutating preflight, stale/revoked/duplicate claims, exactly one concurrent claim, live revocation and terminal refusal. JSON observations are retained as a minimized local acceptance artifact only, not imported into target_static_reports; static report ingestion is denied for this JSON manifest. No public traffic, arbitrary target launcher, persistent JSON report catalog, or generalized JSON-specific recovery/host journal yet. Schema 19 unchanged.

### 2026-12-06 controlled JSON launch acceptance and evidence persistence

Owner ApiJsonLaunch PASS at exact HEAD e169143: 78 pytest in 6.17s, eight script checks in 95.24s, artifact qaforge-m1-focus-2464a15a. Actual PostgreSQL preflight, concurrent claim and revocation, exact ordered committed reservations, write-once manifest, two real TLS GETs and SNI, kernel counters 16 accepted / 3 denied, role cleanup, terminal refusal and static import refusal verified. Focused acceptance only, not full M1/M2.

M2.6 persistent controlled TLS JSON reports: schema 20 adds separate target_json_reports keyed to the durable session. Only a trusted local importer with an explicit cleanup_verified acknowledgement accepts the exact canonical claimed JSON launch and completed session with all reserved members. Strict report envelope, exact ordered operation identity, legal status/outcome pairs, count consistency, and no extra fields. Exact retries are idempotent and changed reports refused; HTML reports are separate. A bounded private manifest is retained for read-time integrity validation and contains synthetic contract definitions, not upstream response bodies. Authenticated read-only list and detail endpoints are strictly scoped to project/environment, revalidate the canonical manifest, session and contract identities, report shape and digest, and never expose the private manifest. API testing shows recent controlled TLS JSON evidence and matched/mismatched operations. This is structural and provenance validation of trusted host observations, not independent proof of response contents or verified user identity. No external target execution, arbitrary URL launcher, HTTP import endpoint, raw body storage or new network authority. No historical report backfill.

### 2026-12-07 TLS report acceptance and JSON recovery

Owner ApiTlsReports PASS at exact HEAD 5614528: 27 Python cases in 0.53s and one native UI case in 2.75s; 14 script checks in 118.88s; artifact qaforge-m1-focus-faedfe39. Real two-read isolated TLS topology and kernel counters, idempotent minimized report import, wrong/partial/changed report refusal, responsive scoped UI, genuine v19->v20 migration, exact nonempty backup-v12 fingerprint restoration and API recreation verified. Report SHA-256 2d6c0c13d651d42e100ea708dcff7ba8ad356f780857cb0087efc05df1e277a4. Focused acceptance only.

M2.6 controlled JSON interrupted-session recovery increment: JSON-specific recovery wrapper decodes the canonical manifest and delegates to the existing durable expired-session transition with exact digest and trusted cleanup acknowledgement. Shared host cleanup now supports the explicit JSON role profile, preserving static as default. The five disposable JSON containers carry session, manifest and project ownership labels; discovery cross-checks exact role names and immutable IDs, validates all labels before deleting any role, then verifies absence and allows an idempotent empty retry. The native recovery branch claims a 20-second session and pauses after the first real admitted TLS GET; host kills the broker and checks one upstream read, one durable consumed reservation, no terminal report, denial of duplicate claim, wrong manifest, missing cleanup and premature recovery. Wrong host ownership digest must refuse before deletion. After exact role cleanup and expiry, recovery marks the existing row failed, retains spent budget, and refuses relaunch, later admissions, terminal success rewrite and report import. No schema change, no new HTTP route, no automatic restart, no public target execution. This remains a disposable controlled harness, not a general launcher, a crash-safe host journal, or automatic recovery across a complete host failure. Network/volume cleanup remains the existing fixture finally path; the ownership helper validates containers only.


### 2026-12-07 — M2.3 controlled host resource intent

Manifest-bound static/JSON disposable launches persist a bounded write-once resource intent (project, profile, session, manifest SHA-256) beside the retained exact manifest before provisioning. Network and local volumes carry the same ownership labels as role containers; recovery cross-checks exact derived names and labels, refuses ambiguous storage before deleting roles, removes exact IDs/names without force-volume or prune, and verifies absence. JSON normal completion and interrupted recovery in both profiles clean storage before trusted verification/recovery; static normal/cancelled cleanup in finally. Legacy nonmanifest path unchanged. New focused TargetStaticRecovery and updated ApiJsonRecovery native gates pending; see HANDOFF.md for commands. Trust model: exclusive cooperative host, intact local files, responsive Docker; no automatic recovery, arbitrary external target, durable helper-container journal or atomic multi-resource cleanup. Docker volume identity is name-based. No schema migration or permission expansion. Owner defers remaining UX polish until final phase.


### 2026-12-07 — Consolidated M2.3 controlled supervisor and acceptance

Owner prior ApiJsonLaunch PASS: 8 checks / 78 pytest, 57.54s, artifact qaforge-m1-focus-16c3bd08, two pinned reads, kernel 16/3, exact role/storage cleanup and minimized result verification; exact HEAD not in log. New project-scoped Windows mutex coordinates cooperative static/JSON supervisors and explicit recovery across checkouts. Transient init/certificate/stage/firewall containers have exact names/ownership labels and participate in journal cleanup before storage. Standalone recovery requires explicit interrupted confirmation and exact disposable project, session, profile and digest; optional expired ledger transition only after resource absence, exact Compose API project/service/ID, canonical manifest decode and existing DB expiry checks. Shared CLI is trusted local only; no new execution permission. Native TargetHostRecovery simulates killed independent PowerShell supervisor with partial provisioned resources, validates exclusive lock, wrong digest, cleanup retry and unrelated volume preservation. Single Test-M2.3.ps1 executes 14 controlled stages with clean SHA, logs, result/evidence cross-check, exact project-prefixed/registered job absence after teardown and fail-fast summary; optional cold build and watchdog. On watchdog failure child termination does not prove Docker cleanup. Native acceptance pending. Full host/daemon/power loss, general production provisioning, per-call Docker responsiveness and real authorized staging pilot remain separate open gates. No public traffic or schema changes.


### 2026-12-07 — Controlled M2.3 batch acceptance

Owner native Windows Git Bash/PowerShell Docker Desktop output at exact 6d6d5d49222b809c6966c5a3845fa56c4a5dbfc2: PASS 14/14 controlled M2.3 stages, 120 script checks (overlap possible), zero failed stages, post-teardown record for every stage and aggregate provenance checks passed. Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084`. Batch artifact m2-3-acceptance-d3460a5dc0cd42c3a7df5a3dad2e1983/summary.json. Sum of printed stage durations 813.25s (not measured wall-clock total). Summary JSON and full pytest logs not supplied; do not infer aggregate pytest counts. Earlier runner failure superseded by successful corrected run; exact original root cause remains unconfirmed. No production release, external staging pilot, full daemon/power-loss recovery or generalized production provisioner acceptance. No rerun for this documentation-only checkpoint. See HANDOFF.md and PROGRESS.md for remaining work and detailed per-stage results.


### 2026-12-07 — Controlled host hardening and provisioning review

New controlled host-hardening candidate after the owner accepted exact 6d6d5d4 (14 stages, 120 checks). bdb4b2c adds selected-journal reconciliation: Reconcile-M2ControlledRun.ps1 is read-only by default, derives exact project/session/profile/digest from the operator-selected intact journal, validates retained manifest and independent Docker ownership labels/names under the project mutex, and requires explicit -ConfirmInterrupted before deleting exact resources; optional -RecoverExpiredSession uses existing exact Compose API and expiry-only ledger transition. It can be called from a new PowerShell process after supervisor loss; no automatic recovery, daemon restart or power-loss acceptance. c4a79fd moves manifest broker supervision (fresh exact claim, bounded spawn child, terminal accounting, no direct transport) into reusable target_roles.py and adds operator-facing Invoke-M2ControlledRun.ps1 for fixed static/JSON disposable profiles, wrapping existing actual fixture runs and recording provenance/cleanup summaries. 321bc4d routes static/JSON topology Docker commands, staging stdin, terminal controls and reconciliation through a Windows native adapter with argument quoting, asynchronous pipe capture and monotonic timeout (ordinary calls 20s, readiness probes 5s, attached run/start/wait up to 120s). Timeout kills the client only; daemon action may remain in flight and cleanup is not proved. Output limit is checked after capture, not a hard in-memory cap. Image builds/outer Compose and legacy unrelated scripts still use existing watchdogs, not universal per-call deadlines. 5777a0d adds read-only static provisioning review bound to the exact fresh manifest and public firewall rule hash, role isolation/mount/credential requirements, explicit false kernel/image verification and external execution; no provisioning or route activation. Native tests exercise review with synthetic logical address only. The consolidated script now contains 15 stages (adds TargetLifecycle; TargetLifecycle and ApiTlsReports go through the operator command), expands TargetHostRecovery with stdout/stderr/exit, ASCII stdin, quoting, timeout and journal inspection/reconciliation controls, and adds blocked-stdin watchdog control. No DB schema/API permission expansion, persistent workspace changes or public target execution. Native acceptance pending on the exact new candidate; prior 14/14 result applies to 6d6d5d4 only. Run Test-M2.3.ps1 once (15 controlled stages); see HANDOFF.md for commands and limitations. No general production provisioning or external authorization is asserted.


### 2026-12-07 — Host hardening consolidated acceptance

Owner native Windows Git Bash/PowerShell Docker Desktop output at exact 50fb62aaca0b5f6b4f7ac344316de5b7d70ad13e: PowerShell syntax preflight PASS (42 tracked files); 15/15 controlled stages PASS, 136 script checks (overlap possible), zero failed stages, post-teardown evidence and aggregate provenance checks passed. Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084`. Batch artifact m2-3-acceptance-dce0f748dd1e4e1fb0642e82dc31b07d/summary.json. Sum of printed stage durations 1046.56s (not measured wall-clock total). Static operator summary controlled-run-9fd72b2490754ade845a68b6d5461f10/summary.json; JSON operator summary controlled-run-10d933f5a6c5419e829246c72d98ca7b/summary.json. Prior 6cb974c parse failure superseded by successful corrected run. Summary JSON and full pytest logs not supplied, aggregate pytest count unknown. Controlled acceptance only: generalized production provisioner, independent real-destination egress, actual daemon/OS/power-loss validation and explicitly authorized staging pilot remain open. No external traffic or production release accepted.
No rerun for documentation-only changes. See HANDOFF.md and PROGRESS.md for details.


### 2026-12-08 — Northstar Test Lab

Owner requested a fictional web application instead of the live personal-data application. Added independent Northstar Test Lab in backend/testlab: stdlib HTTP server, clean/defective versions, four linked HTML routes (/, /catalog, /orders, /support), two JSON endpoints, disabled support form, all writes denied, no database, no credentials and no outbound connections. compose.testlab.yaml publishes only localhost 3101/3102, separate Compose project and no volumes; do not expose externally. Added native TargetLab gate: genuine HTTP smoke tests, then separate TLS lab process per variant on existing manifest-owned internal topology with separate QAForge disposable projects, exact four-path budget, private certificate, actual Chromium, durable reservations, independent kernel firewall and strict SNI/GET sequence. Clean expected all 200; defective expected 200,404,500,200. Observations not confirmed findings. Fixture-only logical example.com mapping retained; no public traffic, arbitrary target launcher, external DNS or private IP exception. Added TargetLab as stage 16 of future consolidated Test-M2.3.ps1. Existing 15-stage result remains prior evidence. Focused TargetLab is immediate next operator gate; no full repeat for this increment. Native Windows/Docker execution not available to assistant; source inspected only unless separately recorded. No schema or persistent workspace mutation.


### 2026-12-09 — Standalone lab port allocation

Owner reports existing applications on the originally proposed ports 3101/3102. The supplied process table lists names/PIDs, not socket bindings; other occupied ports are unknown. Changed both optional standalone Compose publications from fixed host ports to `127.0.0.1::8080`, delegating available-port allocation to Docker rather than guessing or stopping existing services. Retrieve actual ports with `docker compose -p qaforge-testlab -f compose.testlab.yaml port clean 8080` and the corresponding defective command. The isolated TargetLab gate uses private networks and no target host-port publication; its disposable API port 18084 is unchanged and must still be free. No existing application, database, schema, tunnel or accepted runtime changed. Compose syntax/binding behavior on the Windows reference host is not executed here; optional standalone start is not a prerequisite for the pending focused gate.
