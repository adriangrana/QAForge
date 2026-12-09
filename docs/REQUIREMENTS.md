# Product requirements

Status: initial specification, all functionality planned unless PROGRESS.md records evidence.

## Product goal

An operator supplies an authorized web target, scope and safety policy, selects Start, and QAForge explores, tests, records evidence and produces reproducible findings without intervention inside those bounds. It runs without a language model or external AI service. A run is finite by default; continuous operation means scheduled bounded runs, not an uncontrolled infinite crawler.

## Functional requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | Create project with target, allowed origins/routes, environment, budgets and policy; reject unsafe configuration | MVP |
| FR-02 | Start, observe and cancel a bounded run from dashboard; persist state and actionable diagnostics | MVP |
| FR-03 | Discover navigable states and semantic controls; store state graph, unique transitions and unexplored frontier | MVP |
| FR-04 | Generate deterministic seeded form tests using HTML constraints, equivalence partitioning and boundary values; respect explicit write permissions | MVP |
| FR-05 | Execute Playwright actions in isolated contexts, observe console/network/navigation, capture sanitized evidence | MVP |
| FR-06 | Classify findings by oracle and reproduce from clean state; deduplicate and show expected vs actual with evidence | MVP |
| FR-07 | Export a replayable Playwright test or honest blocked-export status, plus machine-readable JSON report | MVP |
| FR-08 | Run regression suite against a new deployment; track history, baseline approval and differences | v0.2 |
| FR-09 | Use OpenAPI/schema contracts, user-provided assertions and invariants; authorized bounded API tests | v0.2 |
| FR-10 | Accessibility rules and stable visual baselines with explicit masks and approvals | v0.3 |
| FR-11 | Configure test identities, authentication state and deterministic reset/seed adapters | v0.2 |
| FR-12 | Scheduled runs, build/commit metadata, CI exit codes and optional GitHub/Jira/Azure DevOps issue outbox | v0.3 |
| FR-13 | Risk/coverage-based prioritization from history; explain why an action was selected | v0.3 |
| FR-14 | Browser matrix, safe selector repair suggestions, multiple projects/workers | later |

## Dashboard

Project setup → run view (elapsed time, budget, state, current action, stop/pause where implemented) → coverage graph → test executions → finding detail with replay steps and evidence → regression history. Show queued/running/blocked/skipped/failed distinctly. Label coverage as discovered states/actions, not percent of all possible pages. Display actual denominators. No fake live data.

## Non-functional requirements

- No LLM dependency at build/test runtime of the product; development agents may write source code. No API keys for AI. No token cost; compute, hosting and storage still cost resources.
- Replayable seeded plans; same inputs and fixture yield same plan and expected outcomes. Record non-deterministic external conditions rather than promise perfect reproduction.
- Local-first, portable Docker Compose, documented one-command demo, explicit supported OS/browser matrix.
- Secure by default: scope, deny-by-default writes, isolation, secret redaction, limits, cancellation, audit trail. See SECURITY.md.
- Bounded resource use: proposed demo default 5 minutes, 100 browser actions, 50 states, 1 active run per project, 2 requests/s sustained with bounded bursts and 1000 total requests; configurable with hard server limits. Requests include assets and retries. Do not silently drop coverage due to limits.
- Reliability: durable runs/events, leases, idempotency, bounded retries, no duplicate side effects after worker loss.
- Accessibility of the dashboard, structured logs, typed API contracts, migration/backup procedure, versioned artifacts.

## Acceptance boundary

MVP succeeds when a seeded local demo can be started from the dashboard, discovered and tested automatically within configured budgets, has at least one reproducible technical or contract defect with sanitized evidence, exports a replayable test, and shows persisted results after refresh. A clean demo must not falsely label expected validation as a defect. Scope escape, unauthorized writes and secrets in artifacts are release blockers.

## Non-goals / limitations

No penetration testing, credential guessing, CAPTCHA bypass, real purchase automation, unsolicited testing, or unrestricted production mutation. No automatic discovery of arbitrary business rules from DOM alone. No automatic code modification of the target. No guarantee of full coverage or bug-free software. No autonomous approval of changed baselines or silent self-healing. No public SaaS until tenancy and operational controls are implemented and tested.

See IMPLEMENTATION_PLAN.md for staged delivery and acceptance gates.


## M2 implementation clarification — project, environment and run scopes

FR-01 original Environment entity is implemented on the M2 development branch for the isolated fixture only: one default environment per project, additional immutable named fixture environments, inherited or narrower authorized scope, environment-specific saved limits, membership checks and scoped job/report history. Existing data migration and live acceptance are pending. A real URL, secret reference, authorization evidence and external egress require later gates. No environment name authorizes a target.

FR-06 and FR-08: independent Findings and State explorer are cross-run workspaces; run detail retains exact observations, reproducible tests and evidence. The first bounded implementation groups confirmed occurrences and logical graph observations from the latest 50 scoped completed reports, labels truncation, retains source provenance and never treats absence as a verified resolution. Full historical occurrence persistence, approved baseline/build comparison and saved regression suites remain pending. All-environment filtering does not authorize an execution or imply a replay path across environments.


### UI anomaly candidates (M2 refinement)
During controlled exploration, a read-only probe may produce bounded objective UI candidates: broken visible images, page horizontal overflow, single-line clipping and obstructed controls. Output must omit arbitrary text, input values and target-specific selectors; retain rule version and observation context. Intentional overlap, ellipsis and modal behavior require negative controls. Confirm only against an approved rule/contract with reproducible observation; otherwise label candidate. Initial static probe exists; run persistence, independent replay, review UI and approved evidence remain pending. M3 adds approved baselines, responsive comparisons and accessibility.


External read admission (prototype): explicit trusted approval must bind project, environment, exact scope and request budget to a bounded validity period; missing, revoked, expired or changed approval denies admission. Denied policy must not resolve or dial; failed destination validation consumes the reserved attempt. No redirect, retry, secret propagation or raw response persistence. Safe GET semantics must be explicitly approved. Current components are offline-tested, not an enabled external-run workflow.


M2.3 configuration slice: an authenticated local operator may save a draft with exact HTTPS origin, GET path allowlist, environment-narrowed request budget and 1–168 hour validity. Explicit scope acknowledgment grants a recorded approval only. Revoke at any time; changed configuration/expired or revoked approval needs new proposal. Display status, expiration and disabled external execution; all histories retained up to 20 proposals per environment, no in-place renewal. External jobs must remain rejected until separate safety acceptance.


## M2.3 owner UX feedback — 2026-12-05

Owner screenshot of schema-10 Projects showed all create forms permanently visible and asked to nest Environments under Projects in sidebar, open creation on demand, and locate each environment URL. Commit d9c17e6 on schema-11 feature/m2-target-config separates Projects (project list, current project policy, Manage environments, + New project) and Environments (indented permanent child navigation item, scoped list, selected environment, + New environment, external target records). Creation forms show only on explicit action, with Cancel and hide on successful save, independent project creation vs run budget, existing idempotency guards retained. Target UI uses + Configure URL and Base URL (HTTPS origin), scoped to concrete environment, no default real URL, preserves separate explicit approval and disabled execution. Follow-up moves open forms to top of grid and labels current fixture origin distinctly; new environments configure target URLs after creation (not one atomic create request). Multiple immutable target proposals may exist per environment; no runtime-active external URL yet. Updated dashboard, environment, target and workspace Chromium acceptance for new navigation, hidden forms, cancellation, scope changes and eight menu destinations; TargetReadiness already exercises environment and target controls including project form visibility/cancel. No schema/API/runtime changes in this UX checkpoint; no actual frontend build or browser tests executed by agent. TargetReadiness expected 26 checks / 160 pytest unchanged; run in separate worktree as previously documented, refreshing its detached checkout if created before this change. Full dashboard and full regression still pending. No persistent upgrade or external execution authorized.


M2.3 durable session prototype: bind a session to a single approved policy identity; constrain request count/duration to target and environment, use database clock, serialize committed attempts, preserve consumed budget across retries/restarts, never automatically renew or refund, deny expired/revoked/cancelled or wrong-scope requests. Keep result bodies out of the ledger. One session per approval is provisional; repeated-run quota and proposal lifecycle require product review. No external runs enabled by this record alone.


Static read prototype: require fresh durable claim for supervised broker; no restart of existing claim; close after child exits or deadline. Accept only strictly supported verified UTF-8 HTML responses. Discover and follow exact approved anchor routes in deterministic bounded BFS; do not infer route coverage or confirmed defects from status alone. Mark incomplete/unavailable observations and link truncation. No raw HTML, link text, cookies or headers persisted in result. Actual production integration remains gated.


Before external connection, separately review the concrete public IPv4 destination set, bind it to exact target/scope identity, deny DNS drift outside that set and validate numeric destination independently before TLS. Do not equate name-service resolution with permission or a network firewall. IPv6 unsupported in first slice; new address review needed on drift. Trusted provisioning, independent OS restriction and live-run acceptance remain required.


External connector must receive only exact committed reservation ordinal, reviewed numeric IP and exact allowed path over private session-specific IPC. Derive hostname/GET/443 from trusted immutable plan; deny replay, mismatched plan and malformed frames. No DNS, DB, browser access or direct fallback. Never restart connector in same session. Independently enforce OS egress and hard deadline before live use.


Persist one minimized static observation report per completed session, enforce approved path graph and bounded BFS/attempt accounting, maintain source provenance and immutable digest/idempotency. Expose read-only scoped list/detail; do not infer confirmed defects or completeness. No raw content or public upload. Controlled fixture reports must be distinguished from actual live reports.


Expose stored static observations in a distinct Reports view with exact scoped list/detail, observed pages/statuses, unavailable observations, request count, stop reason, observed links and original report JSON export. Explicitly label controlled provenance and no confirmed defects/coverage. Clear previous scope results and show empty/error states. No new menu destination or external execution activation required for this view.


A launch manifest must bind exact session/approval and reviewed egress set to the requested start route and constrained budgets, with short expiration and canonical integrity digest. Preparation is nonmutating; live revalidation and unique claim occur atomically at supervised launch. No DNS-derived auto-approval or automatic retries. Trusted host independently retains digest and exact manifest across processes.


All launch roles must independently verify one exact staged manifest and receive readonly configuration. The browser worker uses manifest scope/start/budgets, requests sandboxed Chromium and outputs only minimized typed observations after its own successful close. Import is bound to the same plan. Host must enforce complete process/container deadlines and cleanup; controlled fixed-count fixture is not sufficient for production whole-run status.

Whole-run completion must be independent of request count and tied to a trusted host terminal decision after verifying browser exit. A browser cannot publish that decision through its IPC volume. Terminal publication is write-once; missing/invalid decision or failed/timed-out worker must not be reported as completed. Cancelled accounting exists but full native host cancellation and verified cleanup remain outstanding.

### M2 batch acceptance boundaries

Controlled cancellation must prevent further reservations and success reports and verify exact container absence. Interrupted recovery must wait for durable expiry, preserve spent budget and be idempotent; never relaunch. Manifest-bound sessions must reject a different or omitted manifest at report import/recovery. Comparison must require compatible scoped reports and distinguish unobserved evidence from confirmed changes. Contract preview must not fetch references, send requests, persist input, or expand configured authorization. General execution and cross-build regression are separate requirements.

### M2.5 first test library slice

Saved tests must retain source report identity, source scope and canonical replay-plan digest. Only confirmed replayable cases are eligible. Explicit save, individual export and bounded replay are supported; no claim of general regression suites or external test support.

### M2.5 suite increment

A suite groups 1–10 distinct saved tests from a single environment, has immutable ordered membership and explicitly selected fixture mode. Launch all or none under queue capacity and scoped provenance. History must report actual individual results; incomplete outcomes are not passes. Native acceptance pending.

### M2.5 regression reference

The operator may save one fully observed labelled run as immutable baseline per suite and compare exact compatible candidate evidence. Build labels are annotations only. Incomplete evidence must not imply a fix or successful regression. Native acceptance pending.

### M2.6 first increment

M2.6 API testing first vertical slice: read-only OpenAPI GET status assertions against existing manifest-bound completed controlled static observations. Uses the existing bounded JSON preview, exact scope and canonical report digest/structure check. Distinguishes declared, undeclared and unverified statuses; skipped operations counted without exposing excluded strings. No new target connection, no contract persistence, no arbitrary executable input. A declared 404 is not a healthy response and an unvisited path cannot pass. Response is bound to session, target, policy, manifest, report and exact raw contract SHA-256. This checks observed HTML document statuses (currently 200/404/500), not live JSON API calls or response schemas. UI appears in Test automation; requires a saved observation in a specific environment. Schema stays 17. Live API testing with JSON schema and business assertions remains a separate requirement. Native acceptance pending.

### M2.6 controlled JSON first execution

M2.6 standalone synthetic JSON contract runner: exact fixed logical origin http://qaforge-api.invalid and three fixed GET paths, actual HTTP to an ephemeral IPv4 loopback server without forwarding, caller-selected clean/defective fixtures, bounded 16 KiB raw contract and response, one request per declared path (up to three), no retries. Strict explicit OpenAPI 3.1.0 subset, exact response statuses, application/json, shallow object required fields, boolean/integer/string/null types, scalar const and additionalProperties boolean; unsupported input rejected rather than ignored. Report includes only fixed paths, HTTP status, assertion outcome, mode, exact contract hash and admission counters, never response values. Clean fixture matches three assertions; defective fixture has constant mismatch, scalar type mismatch and undeclared 503. Completion and all_matched are separate; CLI exit 0 means execution complete, not assertions passed. Existing API/web/dispatcher and schema 17 unchanged. No general OpenAPI validator, arbitrary URLs, external DNS/egress, live API route or durable job persistence yet. Integration into durable jobs and general API testing is not complete. Native isolation gate pending.

### Durable synthetic API job increment

M2.6 durable fixed JSON jobs: schema 18 extends fixture_jobs with job_kind (historical browser default), fixed contract digest, minimized API result and result digest. Existing global queue capacity, advisory lock, host mutex, claim/lease, start authorization, cancellation, verified container removal, stale lease recovery and terminal event protocol are shared. API job uses the immutable code-defined fixture-json-v1 preset (three exact synthetic loopback GETs), explicit clean/defective mode, fixed 3 actions/requests, 1 state slot and 5-second supervised deadline; environment defaults must accommodate the fixed budget. Worker runs under existing isolated Docker settings, without browser, external network, DB credentials or raw response persistence. Trusted completion validates exact report schema, source, mode, digest, member order, HTTP statuses, assertion classification, counts and transport audit. Completed means execution finished, not all assertions matched. Invalid completed report fails closed; cancelled or failed jobs have no completed result. New scoped API route queues/lists fixed JSON jobs with shared idempotency keys. API testing launches and lists jobs; Test runs exposes JSON-specific results and lifecycle, not browser activity. No user-supplied contracts or URLs in this durable path, no new network permission or public targets. The existing offline OpenAPI status checker and standalone bounded contract parser remain available. Native acceptance pending. General authorized external JSON API execution and arbitrary contract persistence remain separate requirements.

### Saved synthetic JSON contracts

M2.6 reusable synthetic contracts: schema 19 adds fixture_api_contracts and a nullable job foreign key bound to exact project, environment and contract SHA-256. Per-environment immutable catalog capped at 30; unique case-insensitive name and canonical content digest; same exact name/content save idempotent, conflicts refused. The existing bounded OpenAPI 3.1 subset is retained (up to 16 KiB, one to three exact synthetic loopback GETs only), descriptive info/description discarded, required list sorted and optional additionalProperties normalized before canonical hashing. Supported assertion values remain operator supplied; no credentials or real customer data are appropriate. API testing can paste/save/select a contract and enqueue either saved or original built-in preset. Dispatcher obtains the exact bytes from the trusted claim, verifies SHA-256, copies via a temporary host file into the inert isolated container, deletes the host temporary file in finally, and rechecks authorization before start. A hard host loss during staging may leave that non-secret synthetic temp file for operator cleanup. No contract bytes in worker argv or public list/result responses; worker independently checks canonical bytes and digest, runs a private supervised copy, and completion validates operation membership, counts, status classifications and exact stored contract digest. Existing queue, budget ceilings, cancellation, recovery and browser flow unchanged. Synthetic-only; no external URLs or network permissions added, no edits/deletes, no general JSON Schema validation or arbitrary live API testing. Native acceptance pending.

### M2.6 scalar assertion increment

M2.6 bounded scalar assertion extension: existing synthetic OpenAPI 3.1 subset now accepts integer minimum/maximum/exclusiveMinimum/exclusiveMaximum (integer bounds within ±10^12), string minLength/maxLength (0–256 Unicode code points), and homogeneous unique scalar enum of 1–16 members. Boolean is not integer. Rules with unknown keywords, invalid types, contradictory integer/string ranges, unsatisfiable const or enum intersection are rejected; regex, arbitrary expressions, decimals, nested schemas and full JSON Schema remain unsupported. Existing type/required/additionalProperties structural checks precede value checks. New rule violations map to existing value_mismatch classification, and prior contracts/results keep canonical bytes, digest and shape. Enum order is retained in canonical bytes. No change to fixture paths, host dispatcher, UI, DB schema 19 or external authorization. Native isolated gate pending.

### M2.6 JSON transport component

M2.6 controlled JSON TLS prototype: ConnectorPlan retains the original HTML digest and default behavior; optional JSON binding switches the digest domain to connector-json-v1 and requires the separate JsonDocument type. Transport accepts exactly application/json, one unambiguous bounded Content-Length, identity encoding and nonredirect final HTTP status; body cap 16 KiB, explicit Accept header, no cookies/credentials/redirects/retries. A distinct immutable JsonProbePlan binds a canonical synthetic contract to the exact session, project, environment, policy, egress, budget and contract digest. It accepts only the existing controlled example.com fixture logical origin and 1.1.1.1 logical address with the exact synthetic contract path allowlist and matching total attempt cap. These public-looking values are test identities, mapped to loopback only by the test child; never authorize real traffic to them. observe_json uses trusted reserve and still_valid callbacks around the private connector exchange, checks the absolute IPC deadline, and returns only minimized status/outcome and plan/contract digests. No body/header persistence or release to browser. This is a one-read primitive with a bounded total ordinal stream; it does not yet orchestrate one read per contract operation, claim a persistent JSON-specific manifest, run under a dedicated kernel firewall, or expose a CLI/UI/API route. No external execution enabled. Static manifest is not a JSON launch authorization. Native isolated gate pending.

### M2.6 controlled JSON launch increment

M2.6 controlled JSON launch increment: distinct canonical controlled-json-launch-v1 manifest with preparation/expiry, exact canonical contract, scoped session/approval and egress binding, fixed fixture-only origin/address, budget and contract digest. The JSON connector profile is bound to the complete launch manifest hash, not the untimed probe hash. Trusted preparation/check are nonmutating; atomic fresh JSON claim reuses target_read_sessions.launch_manifest_sha256 and the existing advisory/environment/target/session locks, no schema migration. Dedicated reserve_json/still_valid_json enforce the exact claimed manifest, next canonical contract member and committed ordinal; duplicate/out-of-order requests and revoked/closed sessions fail closed. Existing generic internal ledger functions remain trusted legacy interfaces and are not an untrusted authorization boundary; the JSON harness exclusively uses the dedicated functions. No general launcher or public API added. The batch observes exactly one GET per contract member or fails without a completed batch, returning minimized status/outcome and digests only. The disposable native harness provisions a private internal TLS fixture network and separate DB-only broker, applies nftables before starting the connector, verifies positive canary baseline and blocked canary packets, stages the plan once read-only, executes two real TLS GETs and validates host-observed exit/cleanup and committed reservations. Native PG controls include nonmutating preflight, stale/revoked/duplicate claims, exactly one concurrent claim, live revocation and terminal refusal. JSON observations are retained as a minimized local acceptance artifact only, not imported into target_static_reports; static report ingestion is denied for this JSON manifest. No public traffic, arbitrary target launcher, persistent JSON report catalog, or generalized JSON-specific recovery/host journal yet. Schema 19 unchanged. Native acceptance pending.

### M2.6 persistent controlled TLS evidence

M2.6 persistent controlled TLS JSON reports: schema 20 adds separate target_json_reports keyed to the durable session. Only a trusted local importer with an explicit cleanup_verified acknowledgement accepts the exact canonical claimed JSON launch and completed session with all reserved members. Strict report envelope, exact ordered operation identity, legal status/outcome pairs, count consistency, and no extra fields. Exact retries are idempotent and changed reports refused; HTML reports are separate. A bounded private manifest is retained for read-time integrity validation and contains synthetic contract definitions, not upstream response bodies. Authenticated read-only list and detail endpoints are strictly scoped to project/environment, revalidate the canonical manifest, session and contract identities, report shape and digest, and never expose the private manifest. API testing shows recent controlled TLS JSON evidence and matched/mismatched operations. This is structural and provenance validation of trusted host observations, not independent proof of response contents or verified user identity. No external target execution, arbitrary URL launcher, HTTP import endpoint, raw body storage or new network authority. No historical report backfill. Native acceptance pending.

### M2.6 JSON recovery increment

M2.6 controlled JSON interrupted-session recovery increment: JSON-specific recovery wrapper decodes the canonical manifest and delegates to the existing durable expired-session transition with exact digest and trusted cleanup acknowledgement. Shared host cleanup now supports the explicit JSON role profile, preserving static as default. The five disposable JSON containers carry session, manifest and project ownership labels; discovery cross-checks exact role names and immutable IDs, validates all labels before deleting any role, then verifies absence and allows an idempotent empty retry. The native recovery branch claims a 20-second session and pauses after the first real admitted TLS GET; host kills the broker and checks one upstream read, one durable consumed reservation, no terminal report, denial of duplicate claim, wrong manifest, missing cleanup and premature recovery. Wrong host ownership digest must refuse before deletion. After exact role cleanup and expiry, recovery marks the existing row failed, retains spent budget, and refuses relaunch, later admissions, terminal success rewrite and report import. No schema change, no new HTTP route, no automatic restart, no public target execution. This remains a disposable controlled harness, not a general launcher, a crash-safe host journal, or automatic recovery across a complete host failure. Network/volume cleanup remains the existing fixture finally path; the ownership helper validates containers only. Native acceptance pending.


### 2026-12-09 — Controlled dashboard lab dispatch

2026-12-09 — Controlled Northstar dashboard launch candidate. Explicit fixed-profile scoped request creates immutable one-use approval using existing schema-20 tables; two reserved .example identities cannot be configured/approved through ordinary external target endpoints. The existing Windows workspace dispatcher claims only these requests, coordinates with existing fixture jobs via host mutex, holds durable active marker before provisioning, uses unique disposable journal-owned resources and immutable lab worker image, private TLS certificate/hostname, internal-only kernel-filtered connector, network-none Chromium. Only trusted broker joins selected workspace storage network. Reports saved only after verified exact cleanup and only if revocation did not win the environment lock; no synthetic expected-status assertions in operator report import. UI Environments contains fixed-profile launch, polling history, request usage, cancel and Reports -> Static observations location. Queued cancellation revokes immediately, running cancellation publishes trusted terminal markers when host can prove it; other interruption/unknown outcome retains marker and blocks dispatch, explicitly restart from original checkout using Start-M1.ps1 -RecoverInterruptedLab after stopping old supervisor and ensuring Docker stable. Recovery verifies marker, scope, manifest and exact ownership; no broad deletion, no relaunch, no budget refund. Added native TargetLab gate extension: existing two isolated lab variants, actual browser queues clean/defective plus cancelled third in nondefault environment, external/ordinary approval isolation and idempotency controls, same local dispatcher processes two, synthetic retained pre-provision marker blocks dispatch and explicit recovery revokes without session, real persisted report dashboard and independent resource absence. Active cancellation/daemon restart/power loss not exercised by this gate. No migration or new fixed ports; general external provisioning, actual external pilot, independent production egress and M2.4 remain open. No assistant Windows/Docker execution; test expectations only. Run one focused suite TargetLab, not the entire 16-stage matrix.
