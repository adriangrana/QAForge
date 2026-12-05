# M1 — first vertical slice: persistent fixture results

Status: initial persistence/API, lifecycle, dashboard, PNG previews and graph validated by maintainer (59 expected script checks, all reported passed). TypeScript regression export passed 60 local script checks as reported; focused replay and warning regression gate passed 98 checks as reported; persisted browser activity passed the 117-check gate as reported; configurable budgets passed 143 checks; persistent fixture projects passed 159 checks; deterministic form generation and the third oracle passed 179 checks; form regression export passed the expanded 179-check gate; focused form replay passed 197 checks as reported; form screenshot evidence passed 202 checks as reported. Integral technical and product acceptance remain open. M0 functional reference gate passed (38 tests). No release.

## Local acceptance (Windows PowerShell / Docker Desktop)

From repository root on `feature/m1-local-mvp`, with Docker Desktop running and a recent Docker Compose supporting `up --wait`:

```powershell
.\scripts\Test-M1.ps1
```

The script uses port 18081 on 127.0.0.1 by default; it must be free. Override with `-Port 18082` or another free port. It generates random temporary credentials in the process environment, builds both images, runs the existing 38 M0 tests, and starts an isolated test Compose project with its own PostgreSQL volume. Browser containers are separate, non-root, sandboxed and run with --network none. Each executes the actual M0 supervisor in clean or defective mode. The script copies the resulting real reports and PNGs into gitignored artifacts/, imports the reports via the trusted operator CLI and queries the real API. It verifies authenticated and unauthenticated responses, graph and findings, exported PNG hashes, import idempotency/conflict handling, invalid report rejection and persistence after both service containers are recreated without deleting the database volume. The disposable test project and its volume are removed in finally; local exported artifacts remain.

First slice local result: 38 M0 tests and 26 M1 checks passed; image builds and PostgreSQL/API recreation succeeded. Later checkpoints below record subsequent successful lifecycle and dashboard validation. The script needs local Docker and PowerShell; neither is available to the agent. Direct package versions are pinned; transitive versions and image digests are not locked. Installation requires network access to package/image registries during build, not browser execution.

## API (all data routes require Bearer token)

- GET /healthz: database health only, no run data.
- GET /api/v1/runs?limit=50: newest imported runs (maximum 100).
- GET /api/v1/runs/{uuid}: full persisted synthetic report.
- GET /api/v1/runs/{uuid}/graph: states and transitions.
- GET /api/v1/runs/{uuid}/findings: persisted findings.

PostgreSQL JSONB is the first durable source of truth; migration 001 is applied transactionally on API startup. The CLI accepts only a bounded, completed sandbox-requested M0 fixture envelope from trusted local operator stdin. A UUID identifies a run; same UUID/same report is idempotent, same UUID/different content is rejected. This is not a public upload feature or arbitrary report sanitizer. No API route accepts paths or external URLs, starts browsers, or serves files. Evidence metadata is in PostgreSQL, actual PNGs remain in the local export folder. The database is not published to the host and the API is mapped only to loopback. Development credentials and owner role are not production authentication/RBAC.

## Historical first-increment follow-up

At that checkpoint, the proposed next steps were: durable project/run state transitions, explicit queued/running/cancel states and isolated worker dispatch. Later add Redis/Celery, event replay, authenticated artifact storage, React UI and deterministic form generation. Preserve the M0 network isolation; do not attach browsers to the control-plane/database network.


## Second increment — durable jobs and isolated dispatcher

Migration 002 introduces PostgreSQL-backed fixture jobs and monotonic status events. The authenticated API accepts POST /api/v1/jobs with an Idempotency-Key UUID header and JSON mode (clean or defective); GET /api/v1/jobs, GET /api/v1/jobs/{id}, POST /api/v1/jobs/{id}/cancel, and GET /api/v1/jobs/{id}/events?after=0 expose lifecycle and replay. No arbitrary URLs or commands are accepted. Existing /runs endpoints return persisted successful results; a completed job and its report share the same UUID.

A trusted local operator invokes scripts/Invoke-M1Worker.ps1 with the active Compose project and artifact root, using the existing API environment variables. The dispatcher claims one job through an internal CLI, runs the unchanged M0 supervisor in a separate network-none container, polls cancellation, copies results locally and removes its container before acknowledging terminal state. API and browser containers have no Docker socket. Result persistence and completion event are atomic. A fixed 120-second lease bounds claims; expired leases fail the job and block further claims until explicit trusted cleanup acknowledgement. No heartbeat or automatic retry yet. Manual recovery requires verifying removal of the named qaforge-job-UUID container before running the recover CLI. This is a local operator trust boundary, not a production scheduler.

Run the same Test-M1.ps1 script from repository root (Git Bash: powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1). It reruns all earlier tests and extends the gate with real queued dispatch, idempotency, exclusive claim, cancellation transitions, lease-expiry controls, event sequence and persistence across container recreation. Claimed-job cancellation and lease expiry controls are synthetic database lifecycle tests without launching a browser; M0 still exercises real browser cancellation. New results pending. Redis/Celery, continuous worker service, WebSockets, authenticated PNG serving, project model and UI remain future increments.


## Third increment — first real dashboard

The maintainer reported 54/54 checks passed for the second increment. This validates the queued fixture dispatcher, durable state transitions and recovery controls on the reference local setup.

Run from Git Bash:

```bash
git pull
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1
```

The previous gate remains intact; an additional explicit Playwright UI acceptance suite runs against the actual API on the disposable project's internal network. It is not the autonomous browser worker, which remains network-none. Expected: 55 script checks including one UI gate; the new tests and frontend build are pending local execution. No GitHub Actions. Direct npm versions are pinned; transitive npm lockfile and dependency audit pending.

After acceptance, launch a persistent local review workspace:

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Start-M1.ps1
```

Open http://127.0.0.1:18080/ and use the token printed in the terminal. Keep the terminal open; the foreground host dispatcher polls the durable queue and starts the isolated browser for fixed fixture jobs. Stop with Ctrl+C; the local database volume is retained. The test script now defaults to 18081, separate from the launcher on 18080. Its worker image also has a unique test-project tag. The launcher saves generated development credentials in gitignored artifacts/m1-local/local-config.json (plaintext local configuration; do not share or commit; keep it with the matching database volume). Run only one launcher for this local project. No credential persistence in browser storage; reconnect after refresh.

The UI currently polls REST, with event cursor replay, not WebSocket streaming. Evidence files remain local; the UI exposes their metadata only. Real form testing, project management, regression export and production-grade job transport are not implemented. If dispatcher interruption leaves an unresolved lease, use the previously documented manual recovery after verifying container removal.


## Fourth increment — authenticated evidence and interactive graph

### Validation baseline

The previous local run finished with **55 checks passed**, including **1 passed in 4.27s** for the explicit dashboard pytest suite. The manual review also produced 4 states / 7 transitions / 2 confirmed findings in Defective mode and 4 / 7 / 0 in Clean mode. These results validate the previous dashboard, not the new image/graph code.

### Current gate

Run from Git Bash (the local launcher may remain open):

```bash
git pull
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1
```

Expected, pending validation: 28 regression + 4 HTTP + 6 isolation/cleanup M0 tests, then 59 M1 script checks. The explicit dashboard acceptance suite now contains two pytest tests. The 59 count includes that suite as one script check, not as two extra script checks. The gate tests valid clean/defective evidence imports, rejects unreferenced and corrupted bytes, verifies actual PNG signatures, sizes and hashes, checks 401 without authentication and 404 for wrong run/hash, displays images and selects graph nodes. The test data is disposable; the persistent local workspace is not deleted.

### Screenshot storage and delivery

Migration 003 stores PNG bytes in PostgreSQL table fixture_evidence, associated with a persisted run UUID and SHA-256 digest. The trusted local importer accepts a complete evidence bundle through stdin only, limited to two fixture PNGs, 512 KiB each, and 2 MiB encoded bundle. The host checks expected filename structure and size; the Python importer checks association with the report, PNG signature, declared byte count and hash. These checks are fixture integrity controls, not a general untrusted-image sanitizer.

Authenticated route: GET /api/v1/runs/{run_id}/evidence/{digest}. Responses are image/png with no-store and nosniff headers; missing, invalid or wrongly associated hashes return 404. The route never reads arbitrary filesystem paths. The API checks stored bytes against the digest before returning them.

Evidence ingestion follows report completion in a separate transaction. There may be a short interval before images are available, or a permanent absence if ingestion fails. The dispatcher retains the original files; use Retry image in the dashboard. No automatic backfill or retention policy is implemented.

For a trusted operator recovering an older local report, with the original folder intact, the local Compose project running and its original environment configured, the existing importer can be invoked in PowerShell:

```powershell
.\scripts\Import-M1Evidence.ps1 -Project qaforge-m1-local -RunId <run-uuid> -Folder <original-run-folder>
```

Replace placeholders with the actual run UUID and folder (normally artifacts/m1-local/<run-uuid>). Do not import unrelated reports or external screenshots. The safer routine visual review is to start a new Defective job; it will generate and ingest fresh evidence. Old reports remain readable without previews.

### Manual visual review

Run Start-M1.ps1 as previously documented, connect using the existing token, and create a new Defective job. Confirm two findings, expand their reproduction/evidence sections, check both actual PNG previews and download one. Select Resource in the graph: the detail should show HTTP 404 and two connected transitions; Reset selection should restore all seven transitions. Clean mode should still have no findings.

No GitHub Actions are used for this increment. Await the maintainer's actual local results before marking it validated.


### Manual review evidence — 2026-12-04

Maintainer screenshots show the new Defective run with 4 states, 7 transitions, 2 confirmed findings and 2/2 matching replays for each. Both PNG previews render and show download links, sizes and digest metadata. Resource and Status are highlighted in the directed graph. A new Clean run shows 4 states, 7 transitions, zero findings and four HTTP 200 nodes. Both runs completed in approximately five seconds each and are present alongside previous saved reports.

Manual rendering review passed. Actual download, node selection/filtering and the new automated 59-check result have not been independently confirmed by the supplied screenshots. Do not mark the automated gate passed without its output.

### Test environment port isolation

A maintainer run stopped at Docker startup because loopback port 18080 was already allocated. The temporary test resources were removed; the 59-check gate did not execute. Test-M1.ps1 now defaults to 18081, supports an optional `-Port` argument, and uses a unique worker image tag passed to the dispatcher. The persistent local project remains on 18080 with its original image tag and database volume. The fix is pending local rerun. No GitHub Actions.


## Fifth increment — individual TypeScript regression export

The maintainer confirmed the previous gate passed after the port/image separation. The expected count was 59 script checks; detailed output and timing were not supplied.

For a confirmed finding, Export Playwright test downloads a .spec.ts generated from the observed click path and two matching replays. The authenticated endpoint is GET /api/v1/runs/{run_id}/findings/{state_id}/regression. It rejects missing/unsupported findings. The fixed template checks healthy HTTP 200 and zero uncaught page errors; it uses only the allowed synthetic fixture URLs, exact link selectors and a local non-forwarding fixture proxy. No generated code is executed by the API.

Run the same Test-M1.ps1 from Git Bash. Expected 60 script checks, with three explicit dashboard/API pytest tests and two explicit isolated export pytest tests, plus the 38 existing M0 tests. The optional export-tests Docker stage adds Node 22 and @playwright/test 1.57.0 only to a separate disposable test image. Its network-none harness regenerates the source from real fixture reports, runs both tests with clean mode (both must pass), then defective mode (both must fail at their corresponding healthy oracle). Expected negative failures inside the Node runner are checked by the Python acceptance harness; the outer pytest suite must pass. The UI test checks actual TS and PNG downloads; the API test checks deterministic bytes and authentication/association.

New gate is pending local execution. Downloaded tests are fixture-specific and require Playwright Test and QAFORGE_FIXTURE_PROXY from the isolated fixture harness; standalone execution against external applications or direct individual replay from the UI is not implemented. No GitHub Actions.


## Sixth increment — focused replay from the dashboard

The maintainer supplied "M1 acceptance: 60 checks passed." Detailed output and timings were not supplied.

Migration 004 stores source run/state IDs, validated path plan and focused replay result on the existing durable job. POST /api/v1/runs/{run_id}/findings/{state_id}/replay requires the operator token and UUID Idempotency-Key header, with a body containing only mode (clean or defective). The dispatcher uses the existing supervisor and network-none worker, executes the exact recorded click path twice from fresh contexts and validates the returned observations before committing the terminal result. No full discovery run or new full report is created. The original source report is not altered. PNG capture for replay-only jobs is not implemented.

Outcome reproduced means both observations match the original signal/status; not_observed means both return HTTP 200 without uncaught errors; otherwise diverged. The terminal job status completed indicates execution finished, not that the application is healthy.

Run the usual Test-M1.ps1. Expected 94 script checks (60 previous + 34 focused replay checks), four explicit dashboard/API tests, two isolated export tests, and existing M0 suites. The new gate covers UI queue/cancel, rejection of unauthorized and out-of-scope requests, both confirmed defects in both fixture modes, idempotency, only the recorded path executed, persistence after restart, and unchanged original report. Not yet executed. No GitHub Actions.

For manual review, stop the old launcher and restart after git pull. Open a previous confirmed finding, choose Defective next to Replay finding, click the button and inspect the new job: expected reproduced, two observations, four navigation actions for a one-click path. Repeat in Clean mode: expected not_observed. These results are specific to the controlled fixture.


### Focused replay result and warning regression gate

Maintainer reported 94 checks passed; two export pytest tests passed in 7.95s. Both defect paths reproduced in Defective mode and were not observed in Clean mode. Each replay performed four navigation actions, persisted two observations, and survived container recreation. The source full report was unchanged.

Four nonfatal PNG-import warnings exposed a dispatcher integration defect: replay-only jobs intentionally have no full-run row or screenshot bundle. The dispatcher now skips PNG import for these jobs; ordinary full-run evidence ingestion remains enabled. The four replay dispatch invocations use WarningAction Stop so any dispatcher warning fails the test, with four additional explicit checks. Rerun the usual local Test-M1.ps1 after pulling. Expected 98 checks passed, no replay evidence-import warnings. The correction has not yet been locally executed. No GitHub Actions.


## Seventh increment — persisted robot activity

Maintainer supplied "M1 acceptance: 98 checks passed." The prior strict warning checks passed; no detailed rerun output or timings were provided.

Migration 005 introduces fixture_job_activity, separate from lifecycle events. The network-none worker emits bounded structured stdout events from actual browser operations; the trusted host dispatcher polls the container logs and appends the validated prefix through a lease-protected CLI. No additional browser network permissions or dependencies. The endpoint GET /api/v1/jobs/{job_id}/activity?after=N requires the operator token and returns at most 100 records. React uses a separate incremental polling cursor and displays receipt times, action counts, navigation, discovery, anomaly and reproduction events. It does not show a live browser video. Old jobs have no activity backfill; failed/cancelled jobs may retain only a partial stream. Successful job completion requires a terminal successful activity event.

Run the usual Test-M1.ps1 after git pull. Expected 117 script checks (98 previous + 19 new activity assertions), five dashboard/API pytest cases and two isolated export pytest cases, alongside the 38 existing M0 tests. The new assertions compare actual action counts and findings with the persisted activity, check cursor and sequence, prove receipt before the job completion timestamp, reject ingestion on a terminal job, check clean-mode absence of anomalies and focused replay activity persistence. UI coverage verifies the feed renders real events; API coverage checks access, cursor and scoped event validation. This is not a measured live delivery latency guarantee. New gate pending local execution; no GitHub Actions.

For manual review, restart the local launcher and create a new Defective job. Select it in Jobs and inspect Robot activity during and after execution. Expect navigation, discovered states, two anomalies and two confirmations, reproduction attempts and a terminal completed worker event. Fast fixture executions may complete before the next dashboard poll. Clean runs have no anomaly or confirmation events. Focused replay jobs show two attempts and no exploration discovery.


## Eighth increment — configurable execution budgets

The maintainer confirmed the previous 117-check activity gate passed; exact console output and timings were not supplied.

Migration 006 adds immutable per-job integer limits. Defaults and hard maxima are 60 actions, 10 discovered states, 100 intercepted requests and 45 supervisor seconds; each can be reduced to 1. The dashboard offers all four controls on new full exploration jobs. API requests can specify the same fields for replay jobs; replay does not perform state discovery. Existing callers without these fields retain the previous defaults. Invalid values return 422 and changes to a reused idempotency key return 409.

The dispatcher forwards the persisted limits to the supervised isolated worker. The time limit bounds supervised work, not Docker startup, export or cleanup. Exhaustion is a failed terminal job with budget_exhausted, not a clean result. A supervised partial envelope is retained locally, with available activity persisted; no successful full-run record is created. This does not yet expose incomplete graph or findings via the API.

Run the usual Test-M1.ps1 after git pull. Expected 143 script checks (117 previous + 26), six explicit dashboard/API pytest cases and two isolated export pytest cases, in addition to the 38 existing M0 tests. The new gate uses four real isolated workers with reduced individual budgets, validates the stored settings, incomplete result and absence of success reports, checks queue continuation, default compatibility and persistence after recreation. The API tests reject out-of-range and non-integer values and verify idempotency; the UI test checks invalid input and a custom queued job. The one-second deadline case is subject to reference-host timing and must be verified locally. No new gate has been executed by the agent. No GitHub Actions.

For manual review, restart the launcher after pulling, set Max actions to 1 and start Defective mode. Expect a failed job with "Budget exhausted — incomplete run", preserved activity and no completed report. Reset limits and repeat; the full reference run should complete normally.


## Ninth increment — persistent fixture projects

The maintainer supplied "M1 acceptance: 143 checks passed." and dashboard screenshots. The previous budget gate is closed.

Migration 007 creates a reserved Default fixture project and assigns all existing jobs/reports to it. Named projects store immutable default budgets and fixed scope. The scope is derived from the same isolated fixture allowlist (GET, four exact routes, no external targets). Authenticated POST /api/v1/projects uses a UUID Idempotency-Key; GET /api/v1/projects and GET /api/v1/projects/{id} read configuration. GET /api/v1/jobs and /api/v1/runs accept optional project_id filters. StartJob accepts project_id; missing budget fields inherit project defaults, and existing clients without project_id use Default fixture. Focused replay inherits source project and rejects explicit mismatch. This is grouping for one operator, not multi-tenant isolation.

Run the usual Test-M1.ps1. Expected 159 script checks (143 previous + 16 project assertions), seven dashboard/API pytest cases, two isolated export pytest cases, and existing M0 suites. The new gate creates a project, runs a real defective exploration and clean focused replay, verifies project association and filtered history, authentication, fixed scope, idempotency and persistence. UI creates/switches projects. API rejects external target configuration and write methods. No local execution by agent. No GitHub Actions.

For manual review, restart the launcher after git pull. The Default fixture project contains existing history. Enter a new project name, set optional defaults using the budget controls and select Create project. Its history starts empty. Start a fixture job, then switch to Default fixture and back. The two histories should remain distinct and the project defaults should be restored. All projects test the same fixture; custom URLs and project editing/deletion are not supported.


## Tenth increment — deterministic scoped form testing

Maintainer supplied "M1 acceptance: 159 checks passed." The project gate is closed.

Migration 008 adds a second explicit project scope, http-demo-form-v1. Existing/default projects retain http-demo-v1 GET-only behavior. Create a form project with default limits, then launch Defective and Clean runs. The runner inspects the actual catalog form and generates six bounded synthetic cases: required, invalid-email, below-min, at-min, at-max and conflict. The fixed versioned contract expects HTTP 400, 400, 400, 200, 200 and 409 respectively. Defective mode seeds HTTP 500 for at-min; two matching fresh-context reproductions confirm the contract finding. Clean mode should pass all six. This uses a test-only formnovalidate submit control to exercise server validation; it does not claim general client-side validation coverage. No persistent mutation occurs, so fresh contexts suffice for reset.

GET navigation keeps its original exact allowlist. The form guard allows only one exact authorized navigation POST per case, and the independent proxy checks the exact synthetic route, method, host, content type, body limit and finite payload set. Unknown schemas and requests are denied. No external target or arbitrary submission is available. The supervisor enforces existing time and action/request/state budgets. Form suite, transport counts and observed response/replay statuses persist with the report; GET /api/v1/runs/{id}/forms requires the operator token. The dashboard combines confirmed navigation and form defects in the summary, displays form case rows separately and records form events. Form-specific individual replay, screenshots and export are not implemented yet.

Run Test-M1.ps1 after git pull. Expected 179 script checks (159 prior + 20). Two real form-enabled workers must complete with six initial cases each: eight approved POSTs in Defective (two additional reproductions) and six in Clean. The independent policy suite covers the generator, exact browser guard, proxy denials and stored classification validation (four pytest cases); the form dashboard suite verifies real UI results and authentication (one pytest case). The seven existing dashboard/API cases, two export cases and 38 M0 tests remain. The script checks budgets, expected 400/409 handling, exact third defect, zero clean false positives, activity and persistence. Pending local execution; no GitHub Actions.

Manual review: restart the local launcher, use the new project scope selector to create a named Navigation + synthetic form tests project with default limits (60 actions, 10 states, 100 requests, 45 seconds). Start Defective, expect three combined confirmed findings and six generated form cases; then Clean, expect zero and six passed cases. The original graph remains a navigation graph, not form-state coverage.


## Eleventh increment — form-specific Playwright export

Maintainer supplied "M1 acceptance: 179 checks passed." The scoped form generator and third oracle gate is closed as maintainer-reported.

Confirmed form case rows now expose Export form Playwright test. GET /api/v1/runs/{run_id}/forms/{case_id}/regression requires the operator token and returns deterministic TypeScript only for a valid confirmed case in the persisted suite. Expected values come from the versioned fixture contract; the generated code checks the exact DOM schema, authorizes only the fixed catalog GET and a single exact bounded synthetic navigation POST, and asserts the healthy HTTP status. No arbitrary destination, payload or API-side code execution is enabled.

Run Test-M1.ps1 after git pull. The expected script count remains **179** because the existing aggregate export gate now runs **four pytest cases** rather than two, and the existing form dashboard gate is expanded. The new form export test must pass in Clean and fail at the intended HTTP 500 assertion in Defective, with exactly one approved POST per execution. Negative controls reject nonconfirmed cases, changed replay observations and inconsistent transport audit. The dashboard test downloads the real .spec.ts and compares its source with the exporter, and checks 401/404 responses. Existing suites retained. No local execution by agent or GitHub Actions.

For manual review, open a completed Defective form-enabled project report and click Export form Playwright test on the at-min case. The expected filename is qaforge-form-at-min.spec.ts. Clean cases must not expose that button. The file is designed for the existing isolated fixture harness, not arbitrary websites. Focused replay and PNG evidence for form findings remain pending.


## Twelfth increment — focused form replay

Maintainer supplied full local Test-M1.ps1 log for commit 95ad46e on 2026-12-04: 179 script checks passed. Pytest: 28 regression (11.16s), 4 HTTP (6.28s), 6 isolation (9.88s), 7 dashboard/API (7.53s), 4 export (18.88s), 4 form policy (0.22s), 1 form dashboard (1.87s); 54 pytest cases in total, included in aggregate script gates. Node driver emitted EPIPE during the deliberate one-second deadline test; supervisor classified budget_exhausted, no success report was created, the next job completed and the test project was removed. Likely a process teardown race; exact cause not established, not fixed or suppressed. Track shutdown diagnostics for integral M1 review.

Confirmed form cases now expose Replay form finding. The dedicated authenticated POST /api/v1/runs/{run_id}/forms/{case_id}/replay uses the existing job lifecycle and immutable source project, namespaced source_state_id and contract-derived plan. No additional database migration. It runs only the selected case twice from fresh contexts; exact eight actions, two approved POSTs and no exploration. The result is reproduced when both statuses match the original, not_observed when both match the healthy contract, otherwise diverged. No full report or screenshot is created, and the original source digest remains unchanged.

Run Test-M1.ps1 after git pull. Expected 197 script checks (179 + 18) and the existing 54 pytest cases with expanded form-dashboard acceptance. Real replay jobs must complete with HTTP 500/500 in Defective and 200/200 in Clean, preserve source association and history, and survive service recreation. UI acceptance verifies results, queues/cancels a form replay and checks API auth and invalid scope rejection. New gate not executed by agent. No GitHub Actions.

Manual review: restart launcher, open a confirmed at-min form case, choose Defective then Replay form finding; expect reproduced. Repeat Clean; expect not_observed. PNG capture for form findings is still pending.


## Thirteenth increment — form screenshot evidence

Maintainer supplied "M1 acceptance: 197 checks passed." Detailed output not supplied. Earlier EPIPE shutdown diagnostics remain open.

New full form-enabled runs capture the actual loaded synthetic form response during the second matching-status replay. PNG evidence is retained only for confirmed cases, at most one form PNG per run and 512 KiB per image. The response page displays the actual HTTP status without echoing input values. The report includes metadata or an explicit omission reason. Legacy reports without form evidence remain valid. Focused form replay jobs do not capture new screenshots.

The existing fixture_evidence storage and authenticated GET /api/v1/runs/{run_id}/evidence/{digest} are reused. The trusted local importer now verifies the complete combined bundle (maximum three images, 3 MiB encoded input). The form metadata validator rejects unconfirmed evidence, malformed paths/digests, wrong replay index and oversized images. No database migration or arbitrary filesystem access over HTTP.

Run Test-M1.ps1 after git pull. Expected 202 script checks (197 + 5), 55 pytest cases (form-policy suite expanded to five). Checks cover real PNG metadata, local SHA-256 and length, missing form image rejection, complete bundle reimport, no clean-case evidence, legacy metadata compatibility and authenticated byte-identical retrieval/download from the actual dashboard after service recreation. Pending local execution; no GitHub Actions.

Manual review: restart launcher, open the form-enabled project and run a new Defective exploration. Expand Form evidence in the at-min case; expect a real screenshot showing HTTP 500 and a Download PNG link. Clean runs have no defect PNGs. Old reports are not backfilled.


## Integral M1 review

Maintainer reported 202 script checks passed. Exact checkout and detailed output were not supplied. The current UI has been explicitly rejected by the maintainer; no release candidate is authorized. See [M1 acceptance audit](M1_ACCEPTANCE_AUDIT.md) for technical and product UX blockers. A real redesigned dashboard walkthrough and explicit visual approval are required in addition to the complete local technical acceptance suite. No implementation changes or new tests at this documentation checkpoint.

## Product UI iteration 1

First product UI iteration: light neutral canvas, restrained blue accents, semantic status colors, persistent project context, sidebar navigation, Overview, Projects, Test runs and dedicated New run views. Run investigation separates Activity, Findings & tests, State explorer and Replay result. Job history supports search and status filtering. Form finding actions/evidence are outside the case table. Existing API, auth, budgets, replay/export, and persistence contracts unchanged. No mock data or added dependencies.

Run the usual Test-M1.ps1 after pulling; expected 202 script checks and 55 pytest cases. Existing real UI tests now use the dedicated views and tabs and include overflow checks at 1440, 1024 and 390px. Restart Start-M1.ps1 and inspect the real UI for visual review. Not executed by agent; no GitHub Actions. Visual approval remains mandatory.

## Product UI iteration 2 — interactive execution pipeline

Second product UI iteration — execution workspace. Maintainer accepted the general light color direction and organization in local screenshots, but requested replacing the flat Event timeline and Robot activity lists with interactive pipeline nodes. Run progress now displays actual persisted lifecycle records, an unrecorded outcome placeholder while nonterminal, selected record reason/timestamp and expandable technical records. Execution flow groups consecutive observed browser events at operation starts (navigation, replay attempt, form submission, terminal worker event), renders connected selectable cards and exposes exact chronological output, HTTP observations, action counters and receipt times. Follow latest tracks incoming batches; previous/next and first-signal navigation permit inspection without automatic selection changes. Raw activity stream remains available with a signal filter. Completed runs can open recorded findings/replay results from relevant nodes. No fabricated progress percentages, timings, evidence links or inferred causal graph. The selected node describes observed chronological records, not an exact real-time browser position; no backend changes or new dependencies.

Run the usual Test-M1.ps1 after pulling; expected 202 script checks and 55 pytest cases. Existing real browser tests now select persisted lifecycle records, a real HTTP 404 node and form HTTP 500/409 nodes, check exact output, first signal, follow latest and signal filter, ensure a queued-cancelled job has no invented browser steps and verify no page overflow at 1440/1024/390px. Restart Start-M1.ps1 for visual review. Not executed by agent. No GitHub Actions.

## Same-route semantic discovery

Same-route semantic discovery slice: a fixed catalog dialog is now opened by a real, explicitly authorized button click. The worker verifies a unique approved DOM control and closed-to-open dialog state, retains the same URL with a distinct versioned semantic identity, and records a typed open_dialog edge. The browser guard blocks requests during the semantic operation; no new network permission or POST is introduced. One extra action and state count against the existing budgets. New full fixture runs expect five states and eight transitions (four URL states/seven navigation edges plus one dialog state/edge); prior reports remain readable/importable with their original four/seven graph. Focused replay paths do not execute dialog discovery. Full job commits require the new semantic version. The State explorer shows the extra node/edge and source document status; Execution flow shows Opening dialog / Dialog opened (same URL) without inventing a network response. Existing light design is retained.

Run the usual Test-M1.ps1 after pulling. Expected 205 script checks (202 + 3), 58 pytest cases (HTTP suite seven instead of four; other suites unchanged). New tests verify real modal identity, typed edge, budget exhaustion and altered/duplicate control rejection, legacy graph compatibility, persisted telemetry without an invented HTTP response and real UI node selection. Existing form and navigation replay/export checks remain. No local execution by agent. For manual review restart Start-M1.ps1, launch a new full job and inspect State explorer / Activity: Product details (same URL) should connect to Catalog, and Open dialog should appear in the execution trace. Historical graphs stay four/seven. Form-enabled runs share the original limits; the defective full form run is expected to reach exactly 60 actions. No GitHub Actions.

## Navigation frontier increment

Navigation frontier increment: record the active/pending authorized navigation paths and any pending approved catalog dialog action, with observed state and verified transition counts. Full runs include a completed navigation frontier in the persisted graph response. Migration 009 stores a bounded validated summary on budget-exhausted full jobs when the worker returns one, without creating a successful fixture_runs record. The summary is committed atomically with the terminal job status. If the supervisor terminates before a worker report is available, the frontier is unknown; no guessed pending tasks. Focused replay is excluded. Historical graphs remain readable. The UI shows the recorded frontier in State explorer and partial Activity results. This is navigation work only, not a resumable checkpoint, pending form cases, defect replay work or a coverage percentage.

Expected 213 script checks (205 + 8) and the existing 58 pytest cases, with expanded semantic and form-dashboard acceptance. Added checks cover empty completed frontiers, persisted partial summaries for action/state/request limits and survival after recreation; existing UI test inspects the actual max-states=1 job. Maintainer reported the previous semantic discovery suite passed; detailed counts and checkout not provided. New frontier gate not executed by agent. No dependencies, GitHub Actions, merge or external targets.

## Fixture observation minimization (acceptance pending)

Observation minimization increment: versioned fixture-observation-v1 accepts only the known headings, exact scoped links (including the fixed denial trap) and known static JavaScript oracle. Unknown links are omitted with a generic denial; unknown headings/errors fail closed without persisting raw values. Exception messages become fixed diagnostic categories. Actual PNG capture is permitted only for an independently specified static evidence document; unexpected markup causes explicit omission, not a fabricated/redacted image. Form response screenshots follow the same policy. Completed worker envelopes are validated against a bounded field vocabulary before job commit or trusted import; legacy report imports retain their digest but must satisfy the vocabulary. Existing persisted reports are not rewritten. API validation responses no longer echo submitted values. No new dependencies, network permissions or database migration.

Maintainer reported the prior 213-check frontier gate passed; detailed log/checkout not provided. Expected new gate: 215 script checks and 63 pytest cases (four isolated observation controls and one additional dashboard/API case). Browser tests verify visible synthetic canaries, omitted unsafe navigation/form images, preserved legitimate defect and export output, unknown heading/error/exception fail-closed behavior, captured Python output and schema rejection; script checks reject a modified report before persistence. API tests assert 422 bodies do not echo canary values. Local execution pending. This is a fixed-fixture output policy, not general PII detection or proof of arbitrary active-page screenshot safety, driver/subprocess log sanitization, historical-data remediation or protection of arbitrary operator-supplied project names. Further M2 privacy/security gates remain required.

## Live browser cancellation (acceptance pending)

Live cancellation acceptance: a separate Docker build target live-cancel-tests installs a test-only sitecustomize hook that pauses the actual worker for 20 seconds after its first verified synthetic form response, with a live Chromium context. The production runtime target does not activate this hook. The disposable acceptance project queues a real form-enabled job and a successor, launches the existing dispatcher in a temporary PowerShell job, requires a persisted form_submitted event and a live Chromium process from Docker top, then requests cancellation via the real API. Host monotonic timing starts before the cancellation POST and ends only after Docker confirms the exact container is absent and the API confirms cancelled. The gate requires less than five seconds, the durable queued/running/cancelling/cancelled timeline, no successful report, and successful successor execution using the unmodified worker with six passing form cases. A local live-cancellation.json records the measured outcome. The dashboard explicitly distinguishes stop requested from confirmed cancellation; expanded browser acceptance inspects the actual cancelled execution and its retained form activity. The existing production dispatcher cancellation mechanism is unchanged.

Maintainer reported 'M1 acceptance: 215 checks passed.' for observation minimization; detailed log, timings and checkout not supplied. New expected gate: 226 script checks (215 + 11), with the existing 63 pytest cases and expanded dashboard assertions. No local execution by agent. This measures a controlled active browser after a real form response, not every possible cancellation race or a guarantee of zero actions between a cancel request and the next dispatcher poll. The live cancellation request is API-driven; existing browser tests exercise the Cancel job button separately. Forced dispatcher loss, shutdown EPIPE diagnostics, broader threat/resource tests and engineering gates remain open. No new runtime dependency, network permission, migration, GitHub Actions, merge or release.

## Interrupted dispatcher recovery — validated

The foreground dispatcher reconciles expired leases before claiming the next queued job. For each `lease_expired` job it inspects the exact `qaforge-job-<job UUID>` container, forcibly removes it when present, verifies by a second Docker query that it is absent, and atomically marks cleanup verified. The acknowledgement is idempotent. The interrupted job remains failed and is never automatically retried, including form-enabled jobs whose mutation outcome may be uncertain. Persisted lifecycle events and browser activity are retained; queued work can then continue.

The acceptance gate uses the existing test-only paused live-browser image. A separate PowerShell dispatcher process is forcibly terminated after a real `form_submitted` event is persisted while Chromium is active. The test then verifies the orphan, transitions the disposable test lease to expired, invokes a fresh dispatcher and checks exact orphan removal, `lease_expired_recovered`, preserved activity, no full report, one successful successor run, no duplicate form execution and durable audit events.

Executed on 2026-12-04 from the local recovery branch:

```powershell
.\scripts\Test-M1.ps1
```

Observed: `M1 acceptance: 241 checks passed.` Focused pytest results were 28 regression, 7 HTTP browser, 6 isolated cleanup, 8 dashboard/API, 4 export, 5 form policy and 1 form dashboard case. The deliberate one-second supervisor deadline still emitted the known Playwright Node EPIPE diagnostic during teardown; the job correctly remained `budget_exhausted`, created no success report and did not block the successor. This diagnostic remains an open hardening item rather than a suppressed error.

Evidence is controlled-fixture integration only. It does not make external mutable operations safely retryable. M2 recovery requires explicit reset/idempotency semantics and operator review for ambiguous effects.

## Local dispatcher exclusion — independent review

Independent review of Copilot commit 834666421a914ac9b9f571a11fcd5877c4b81cd5 identified a stale-start race: a live suspended host dispatcher could resume Docker run after another dispatcher had reconciled an expired lease. M1 now uses a Windows named mutex scoped to the local Compose project, shared across processes/checkouts on the same host, held across reconciliation, claim, container creation/start, cleanup and completion. A busy dispatcher returns without touching the queue; an abandoned mutex permits reconciliation after owner death. Browser creation is inert (docker create), and a transaction checks the original lease token and running/cancelling state before a separate docker start using the full immutable container ID. Cleanup operates on immutable IDs and verifies absence before acknowledging completion. The previous trusted manual recover command remains an operator-only control, not a way to bypass the host mutex while a dispatcher may still resume. A delayed create after host death can leave a stopped container requiring cleanup; it cannot start a browser without the separate authorized startup step. This is a cooperative single-host Windows dispatcher design, not multi-host fencing, not protection against an administrator invoking Docker or legacy dispatchers, and not a guarantee of zero actions after a cancel request. Stop all old dispatchers before upgrading. No network permissions, runtime dependencies, migration or frontend changes.

Copilot reported 241 script checks passed; its exact full console output has not been supplied. Static inspection confirms all four observation-policy pytest cases remain in Test-M1.ps1, notwithstanding their omission from the summary. Ten additional checks cover wrong/expired/current lease and cancel authorization, a competing real PowerShell dispatcher during a simulated paused pre-create claim, independent absence of both containers, real active-browser exclusion, attempted restart of the removed immutable ID, and unchanged job/event history on repeated recovery. Expected 251 script checks; 63 pytest cases expected unchanged. Local Windows/Docker execution pending; agent inspected source and test changes but has not executed the gate. EPIPE diagnosis remains next after acceptance. No GitHub Actions, merge or release.

## Shared deadline and cooperative browser teardown

Deadline/teardown increment: supervisor and worker now share an absolute monotonic deadline including Python/Playwright startup. The fixed worker checks that deadline before browser launch and bounds launch timeout by remaining time; a final check prevents success after the deadline. On timeout or cancellation the supervisor notifies the fixed worker through a private stop marker and reserves 350 ms of the existing 500 ms process-group cleanup grace for cooperative Playwright teardown. If the worker does not exit, SIGTERM and SIGKILL remain mandatory fallbacks within the original grace/reap bounds. Supervisor status is not converted into success when a cooperative worker exits zero. No exploration budget extension, changed report schema, new dependency or UI change.

Maintainer reported 'M1 acceptance: 251 checks passed' with retained disposable project artifacts qaforge-m1-test-a751f775; exact detailed log and measured timings not supplied. This confirms the previous dispatcher exclusion gate as maintainer-reported. New gate still expects 251 script checks, and 69 pytest cases (32 regression, 7 HTTP, 8 isolation, 4 observation, 8 dashboard/API, 4 export, 5 form policy, 1 form dashboard). Four added supervisor cases exercise cooperative deadline/cancel, unresponsive fallback, and an already expired absolute deadline. Two added isolation cases exercise real cooperative Playwright pipe closure without EPIPE and one-second full fixture deadline with explicit EPIPE observation and worker report availability. The latter requires incomplete outcome and no surviving browser/driver, but does not hide or silently tolerate an EPIPE as resolved: pytest -rP exposes the captured diagnostics. The suspected cause is concurrent process-group teardown and pipe closure; no root-cause reproduction or definitive fix is claimed. Docker is unavailable to the agent, and direct checkout failed DNS; actual isolated acceptance remains pending. Forced termination can still produce diagnostics. No GitHub Actions, merge or release.

## Repeated isolated-worker resource profile

Maintainer reported `M1 acceptance: 251 checks passed.` for the shared-deadline increment, with retained artifact directory `qaforge-m1-test-5d6b86bb`. Detailed pytest results and the one-second EPIPE observation were not provided; the diagnostic remains open. The next local gate retains the existing engine test output and saves the explicit one-second diagnostic in `epipe-diagnostic.txt` without filtering driver errors. It also executes three sequential full form-enabled fixture runs (clean/defective/clean) in a fresh isolated worker container with the existing 2 GiB memory and 256-task limits. The new acceptance test reads Linux cgroup v1/v2 limits and memory events, samples memory and task counts at 50 ms, reads the cumulative kernel memory peak where available, verifies the original action/request bounds, graph, all three defect oracles, exact PNG bundle size/digests, per-run report <=512 KiB and total logical artifacts <=2 MiB, and checks for surviving browser/driver processes. The host copies only `resource-profile.json` from that test container and removes the container. This is measured test evidence, not production telemetry: samples can miss transient peaks, cgroup memory includes cache/harness, task counts include threads, artifact size excludes temporary browser storage, Docker layers and DB, and no long-term disk retention, request-rate or large cyclic graph claim is made.

Expected 253 script checks (251 + diagnostic retained + resource profile) and 70 pytest cases (69 + one resource test). New gate not executed by agent; Docker/Windows acceptance remains local. No runtime, frontend, dependency or schema changes; no GitHub Actions, merge or release. Next: review the retained EPIPE result and measured resources, then address applicable request flood/threat controls and retention/reproducibility.

## Fixed fixture transport admission hardening

Maintainer reported `M1 acceptance: 253 checks passed.` for the resource gate (disposable artifacts qaforge-m1-test-88ebae5d). The exact resource-profile.json values and epipe-diagnostic.txt line were not supplied; measured quantities and EPIPE resolution are not asserted. The fixed, non-forwarding loopback fixture now independently bounds admission to a token bucket with burst 32 and refill 32 requests/second, at most eight simultaneous connection handlers, and two seconds of socket idle timeout. Request budget reservation is atomic and precedes POST body reads, so concurrent requests cannot overshoot the total admitted budget. Saturated connections are closed without spawning a handler, rate/budget denials return HTTP 429, and shutdown closes and joins active handlers. Malformed/unknown requests consume admission, use a generic error body, and duplicate Host or ambiguous body/transfer headers are denied. Exact synthetic form scope and allowed payloads remain unchanged. Actual transport rate/connection/budget exhaustion yields incomplete worker status, not a confirmed application defect; checks precede navigation and form observations, and completed-report validation rejects nonzero transport budget denials or new overload/error counters.

Five new pytest cases cover a deterministic refill clock over real HTTP requests, parallel total-budget admission, real connection-slot exhaustion/recovery, ambiguous headers/unknown method canary, and real Chromium rate exhaustion without false defect, evidence or success. Expected 253 script checks and 75 pytest cases (70 + 5). Local execution pending. Rate is an engineering default for the fixed fixture, not a configurable production SLA or external egress gate. Socket idle timeout is not an absolute per-connection deadline; the process supervisor still enforces the overall deadline. TCP backlog and malformed-request parsing are not equivalent to full adversarial DDoS protection. No schema migration, new dependency or frontend change. Remaining: broader redirect/popup/asset/DOM threat cases, larger cyclic fixture, bounded retention, reproducible builds and product/architecture review. EPIPE remains open pending the previously retained diagnostic. No GitHub Actions, merge or release.

## Explicit browser navigation intent and surface threat controls

Maintainer reported `M1 acceptance: 253 checks passed.` for the transport-admission gate, with retained disposable directory qaforge-m1-test-e9944b76. Detailed logs, EPIPE diagnostic and numerical resource profile remain unavailable in this conversation. The next increment restricts fixed-fixture discovery and form execution to one explicitly armed GET/POST navigation of the original main frame, consumed once and verified after navigation. Browser policy rejects unplanned requests (even same-origin GET assets), unexpected frames/pages/downloads/WebSockets, redirect observations, and mismatched or unavailable frame identity. Browser context route callbacks are not a complete redirect or network security boundary; the existing non-forwarding loopback proxy and Docker network-none isolation remain mandatory independent barriers. Only exact href-only fixture anchors are clicked; the approved modal button and form controls must match their known attribute names and existing typed schema. Inline event handlers and target/download/alternate form control attributes are not authorized. This is a fixed fixture policy, not a proof of arbitrary JavaScript behavior or absolute absence of target-side effects. No change to network permissions, API, database, UI or dependencies. The generated TypeScript regression templates retain their previous independent fixed-scope controls and require a subsequent equivalent review.

Expected 253 script checks and 86 pytest cases (75 + 11): six new isolated real-browser cases for off-origin asset, same-origin asset, subframe, popup, unsolicited synthetic POST even with form scope enabled, and a test-only disallowed redirect with proxy-only positive control. Test-only CSP relaxation exposes attempts to the request gate; the real proxy remains non-forwarding and a reachable local trap must receive zero hits. Five additional browser cases reject altered dialog attributes, target/onclick/download links and altered form attributes. Test cases assert incomplete execution rather than a false application defect, no unsafe screenshot or successful terminal claim, and zero unauthorized form POSTs. Runtime execution pending on the reference Windows/Docker host; static review only by agent. This does not close external DNS/IPv6/metadata/rebinding, browser protocol or arbitrary active-page threats, full export hardening, path/cross-project audit, large graph or retention gates. EPIPE remains open until the retained diagnostic is reviewed. No GitHub Actions, merge or release.

## Generated regression navigation policy and acceptance diagnostics

Maintainer supplied full 558-line output of `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1`, disposable project qaforge-m1-test-3c159803, Windows/Docker Desktop Linux (WSL2 kernel 5.15.167.4), cgroup v1. Observed: 253 script checks and 86 pytest cases passed (36 regression, 13 HTTP, 14 isolation, 1 resource, 4 observation, 8 dashboard/API, 4 export, 5 form policy, 1 forms dashboard). EPIPE observed=False and worker report available=True on the deliberate one-second deadline. Real API cancellation acknowledged with browser container removed in 1.505 seconds (<5). Three sequential form-enabled resource samples: clean 3.289s / 44 actions / 31 requests / 7260 artifact bytes; defective 4.212s / 60 actions / 43 requests / 36612 bytes; clean 3.185s / 44 actions / 31 requests / 7260 bytes. All five states, sampled peak 87 tasks of 256, cumulative kernel memory peak 224505856 bytes of 2147483648, failcnt delta zero. This confirms the tested scenario, not an unconditional resolution of EPIPE or production-scale performance. Final removal of disposable API/DB containers, volume and networks observed. Docker 'No such container' on deliberately restarting removed immutable ID was the expected negative control, not a failed gate.

New increment: both standalone generated TypeScript regression templates embed one shared, fixed navigation-intent policy, using exact main-frame URL/method, one-shot admission, bounded requests, no unexpected surfaces, redirect detection and known control attributes. Form export retains one exact synthetic POST with bounded ASCII payload and known form schema. Unknown JS errors are replaced with a fixed message; form schema comparison avoids printing target-provided field values. Existing healthy-oracle failure messages and deterministic output retained. The non-forwarding fixture and isolated container remain mandatory: the generated source is not an independent arbitrary-target network sandbox, and Playwright runner diagnostics outside the explicitly normalized paths are not generally sanitized. Five new parameterized pytest cases run actual exported TypeScript in Chromium against an unexpected off-origin asset, altered link, altered form, unsolicited POST and unknown JS error canary, requiring the expected failure, zero trap hits and zero unintended POSTs. Expected 253 script checks / 91 pytest cases. New tests not executed by agent. `Test-M1.ps1` now labels intentional negative command attempts with `[EXPECTED REJECTION]` before their diagnostics; output remains visible and existing assertions unchanged. Generic CLI rejection-vs-database-unavailable wording remains a separate diagnostic improvement. No GitHub Actions, merge, UI, schema or dependency changes. Next: larger cyclic graph acceptance, retention and build reproducibility after this gate.

## Larger isolated cyclic HTTP graph acceptance

Maintainer reported `M1 acceptance: 253 checks passed.` for the generated regression policy increment, with retained disposable directory qaforge-m1-test-af92b87a. Expected 91 pytest cases from that increment; detailed individual suite output not supplied. Last full measured log remains qaforge-m1-test-3c159803 (253 checks, 86 pytest, EPIPE not observed, cancellation 1.505 seconds).

Larger cyclic graph acceptance: dedicated `backend/tests/cyclic_acceptance.py` extends the static synthetic HTTP page and observation heading maps only within pytest's scoped monkeypatch fixture. No new runtime mode, API project scope, external authorization, or persisted schema. The same real HTTP runner, browser navigation gate, independently bounded non-forwarding fixture, observation policy and structured activity execute unchanged. Fixed topology: original four routes plus eight ring nodes, four alternate entry points, 27 directed navigation edges, one approved same-URL modal (13 states/28 total transitions), back-edges and depth-two nodes. Independent expected adjacency/path checks verify every edge exactly once, deduplicated state identities and that pending work equals the unverified outgoing edges of discovered states. Cost expectation for clean/defective controls respectively 84/92 actions, 83/91 requests, no false clean findings and both original navigation defects reproduced twice. Repeat the clean run and compare graph/report/activity deterministically. Three independent negative cases exhaust 40 actions, six states or 25 requests, require an incomplete frontier with exact counters, no completed claim and actual browser cleanup. Expanded test reports are deliberately rejected by the existing five-state frontier validator; this is a larger motor acceptance fixture, not a feature for persisting large graphs or a production scalability claim. Test gate runs only inside an isolated disposable Docker container with original 2 GiB and 256 PID limits; output captured in cyclic-acceptance.log. Expected 254 script checks and 96 pytest cases (five added). Not executed by agent. No runtime, frontend, dependency or schema changes, no GitHub Actions, merge or release. Next after gate: retention and build reproducibility; separately track broader export/proxy threats and M1 architecture and product approval.

## Explicit verified local artifact retention

Maintainer reported `M1 acceptance: 254 checks passed.` for larger cyclic graph gate, disposable project qaforge-m1-test-942a61e1. Expected 96 pytest cases; individual timing log not supplied. Last full measured log remains qaforge-m1-test-3c159803.

Conservative local retention: new read-only trusted `qaforge.m1_retention` CLI verifies the original canonical report digest and persisted report, completed full dispatcher job (not focused replay or standalone imported report), age from database job updated_at (default 30 days), and every referenced PNG's persisted length, signature and SHA-256. Missing/incomplete/corrupt database evidence is not eligible. Database errors exit 3, rejected proof input exits 2, legitimate ineligible copies return structured reason. `scripts/Remove-M1LocalArtifacts.ps1` accepts explicit project, artifact root and single UUID; dry-run default, `-Apply` required for deletion. Shares the Windows project dispatcher mutex, independently checks exact container absence, rejects reparse points along paths and unexpected entries, validates local manifest/length/hash, then deletes only verified files and empty directories nonrecursively. No database changes, no automatic deletion, no modification to historical reports, no pruning of sole copies, failed/cancelled/active jobs, focused replay folders, arbitrary folders or disposable test reports whose database was removed. Trusted local operator/filesystem and cooperative same-host processes remain prerequisites; not protection against concurrent malicious host writers or administrators, not crash-atomic multi-file deletion. Database backup/restore, database retention and orphan/failed artifact quotas remain open, so this is not a hard aggregate disk bound. The database is the verified persisted copy, not a separate disaster-recovery backup.

Ten new PowerShell acceptance checks operate only on a separate duplicate of the real defective form run in the unique disposable test project. Deliberately age its DB job timestamp by 31 days and temporarily remove one test-only evidence row, then restore from original artifacts; exercise recent, missing stored evidence, dry run, unexpected file, local PNG corruption, report mismatch, explicit pruning, unchanged report/job, verified remaining PNG bundle and idempotence. Original retained acceptance report folder is not removed. Expected 264 script checks and 96 pytest cases. New gate not executed by agent; Windows/PowerShell/Docker validation pending. No new dependencies, migrations, UI or API endpoints; no GitHub Actions, merge or release. Next: reproducible dependency/build gates and explicit architecture/product acceptance.

## Reproducible dependency candidates — phase 1

Maintainer reported `M1 acceptance: 264 checks passed.` for explicit verified local retention, disposable project qaforge-m1-test-9975db12. Expected 96 pytest cases unchanged; full individual log not supplied. Retention gate is maintainer-reported accepted.

Build reproducibility phase 1 (candidate generation): current worker uses version-only Python snapshot; API uses direct pins, frontend and export harness use npm install, base images/DB use mutable tags. Agent cannot reach Docker or resolve npm/PyPI/Docker Hub DNS; previously supplied console digests are truncated and not usable. No fabricated lock entries or digests. Added `scripts/New-M1BuildLocks.ps1`, `infra/Dockerfile.lock-candidates`, `scripts/build_lock_candidate.py`, and `infra/export-dependencies/package.json`. Explicit local generation resolves current registry manifest digests without repointing runtime tags, uses digest-pinned Python and Node stages for Linux/amd64, resolves real CPython 3.13 wheels, requires SHA-256 for each, verifies fresh venv installation with `--require-hashes`, `--only-binary=:all:`, `pip check` and exact installed versions. Generates frontend/export npm package-lock.json and verifies `npm ci`, actual dashboard TypeScript/Vite build and Playwright CLI availability. Produces a separate ignored `artifacts/m1-lock-candidates-<id>.zip` with four candidate locks, exact base refs (including PostgreSQL), source SHA, platform and file SHA-256/size manifest. Candidate ZIP contains only dependency metadata, no application reports, credentials or runtime files. Build requires registry access and Docker Desktop/Buildx. Newly resolved base/transitive versions may differ from previously accepted cached builds; actual runtime adoption and cold full gate must follow review. Platform-specific wheel lock is intentionally limited to Linux/amd64 CPython 3.13. Native APT/Playwright browser asset snapshotting and byte-identical image reproducibility remain separate residual limitations. No runtime Dockerfile, compose, API, UI, schema or existing test-count changes. Do not mark reproducibility complete. Agent did not execute candidate build. No GitHub Actions, merge or release.

Run from the reference repository checkout:

```powershell
.\scripts\New-M1BuildLocks.ps1
```

Review and return the resulting ZIP before updating runtime build definitions. Existing accepted gate remains 264 checks; no new runtime tests in this phase. Next: verify ZIP manifest and dependency pins, commit reviewed locks and base digests, switch builds to locked installs, run full acceptance with newly built images.

## Locked application dependency builds — phase 2

Maintainer supplied ZIP m1-lock-candidates-80780531.zip generated from ccbd551e2b42a16fbbe322e571724a4e3f1283d7, Linux/amd64, CPython 3.13, on 2026-12-05 UTC. All four source-file byte counts and SHA-256 digests match the manifest; both npm locks had CRLF normalized to LF and their normalized Git blob IDs were independently compared to the uploaded bytes. Nine engine and fifteen API Python distributions locked; npm lock roots match the existing direct pins, all non-root entries have integrity and registry.npmjs.org resolution. No dependency upgrade was requested; transitive versions now fixed to the resolved candidates. Python, Node and PostgreSQL base manifests pinned to the supplied registry digests. Both runtime Python installs enforce wheel hashes, binary-only and pip check; frontend and export use npm ci. Candidate Dockerfile ARG defaults use the reviewed digests to avoid InvalidDefaultArgInFrom while explicit candidate regeneration can override them. M1 reference platform remains linux/amd64; not portable wheel locks for other platforms. Test-M1 accepts -ColdBuild to rebuild engine and API without cached build layers, and rebuild the export/live-cancel stages without cache; existing disposable project and runtime isolation unchanged. Expected 264 script checks and 96 pytest cases unchanged. Candidate install/build success observed in maintainer output, locked runtime adoption not yet executed. Native Debian APT packages and Chromium download artifacts are not independently pinned by this increment; not byte-identical image reproducibility or vulnerability audit. PostgreSQL digest change requires existing volume compatibility/backup review before real workspace upgrade; test uses only disposable DB. Screenshots demonstrate current five-state graph and recorded execution flow, not explicit product acceptance. No GitHub Actions, merge or release. Next after cold acceptance: architecture decision review, backup/restore and final visual/functional milestone acceptance.

## PostgreSQL backup and isolated restoration gate

Maintainer reported `M1 acceptance: 264 checks passed.` for the pinned-build and consolidated job-history increment, disposable project qaforge-m1-test-bcb029a3. Expected 96 pytest cases unchanged. The reported total passes the acceptance gate; exact individual suite output and whether -ColdBuild was used are not independently established by this line.

New explicit logical backup and isolated restoration verification. `scripts/Backup-M1.ps1` requires the API stopped, DB running, drained queue and no unreconciled lease, and holds the same project dispatcher mutex. Uses real PostgreSQL custom-format pg_dump and checks archive TOC with pg_restore --list, copies binary bytes via Docker cp (no PowerShell binary redirection), records archive size/SHA-256 and exact running DB image ID, and compares source row fingerprints before/after dump. `BackupSupport.ps1` computes fixed seven-table row counts and deterministic sorted row SHA-256 aggregates of complete JSONB-converted rows, including report content, PNG bytes, projects, jobs/replay results, events, activity and migrations. `Test-M1Backup.ps1` checks archive digest/size first, then restores transactionally with pg_restore --exit-on-error --single-transaction to a fresh temporary PostgreSQL database using the locally present original image ID, no network/ports/source mounts. Confirms all table fingerprints and migration versions 1–9, removes the temporary container and anonymous volume via docker rm -f -v, and returns a verification record. Only trusted locally generated backups; SHA-256 detects accidental corruption, not authenticity against an attacker able to change both archive and manifest. Backup may contain project/report data; keep private and copy off-host. No role/global database configuration, external files, unimported evidence, or local secrets/config backup. Not a complete disaster recovery orchestration, cross-version restore or an automatic overwrite of a live DB. Requires trusted quiescent single-host workspace, sufficient disk and the source image available. Fingerprint aggregation is appropriate for the bounded M1 fixture database, not a proven scalable backup design.

Eight additional script checks in Test-M1: refuse running API, archive SHA/size, real seven-table content, restored schema and temporary cleanup, exact restored row fingerprints, deliberate corrupt archive rejection, unchanged source fingerprints and source API restart with original run/job intact. Only unique disposable test project stopped; retained archive, manifest and verification.json in backup-control. Expected 272 script checks / 96 pytest cases. New gate not executed by agent. No runtime API, frontend, dependency or migration changes, no GitHub Actions, merge or release. Next: review architecture decisions and remaining acceptance blockers; verify persistent recovery procedure separately if required before release.

Operator procedure: [M1_BACKUP.md](M1_BACKUP.md).

## Focused acceptance workflow — operator feedback

Owner confirmed standalone fingerprint preflight passed at 35b6817 under Windows PowerShell 5.1.26100.10068. Full backup acceptance result not supplied. Owner requested reducing repeated full-suite duration. Extracted the existing eight backup assertions into shared BackupAcceptance.ps1; Test-M1.ps1 still invokes all of them against the broad full fixture history and retains the expected 273 checks / 96 pytest cases. New Test-M1Focused.ps1 supports Fingerprint (host only), Regression, Navigation, Isolation, Observation, Cyclic, Resources, FormPolicy, Exports (existing exact pytest suites in restricted disposable containers), and Backup (one actual completed defective form-enabled job with all three stored evidence PNGs, then the same eight backup assertions; 11 script checks including setup and fingerprint). Backup uses a unique disposable Compose project and separate default port 18082, does not touch the persistent workspace. Focused pytest output is retained as focused-pytest.log; resource measurements are visible there rather than copied as standalone JSON. Focused result is explicitly NOT full acceptance; elapsed wall time includes setup and cleanup. The focused backup does not recreate the full suite's diverse historical replay/cancellation data. UI/dispatcher/retention integration remains in the full gate for now. Use targeted tests after small component changes, run full acceptance before milestone closure and after cross-component changes. No runtime, API, schema, dependency or frontend changes. Existing in-flight owner validation can finish without these changes; no need to restart it. New runner unexecuted by agent, Windows/Docker validation pending. No GitHub Actions, merge or release.

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite Backup
```

## M1 workspace navigation — seven operational destinations

Owner requested continuing the M1 product structure after reviewing the three-entry sidebar. Implemented grouped navigation: Workspace (Overview, Projects, Test runs), Exploration (State explorer, Findings), Management (Reports, Settings). State explorer and Findings are dedicated project-scoped report workspaces, sharing the existing graph/frontier and finding/form/evidence/replay/export components. Selection is preserved when moving between these report workspaces, reset on project switch, with explicit loading/empty states and a link back to the existing unified Jobs history. Reports displays recorded per-execution counts and downloads the exact authenticated JSON API response, including stored report digest and metadata; it is not an aggregate trends report, and PNG bytes are not embedded. Settings displays immutable project scope and saved budgets, opens the real next-run budget configuration, and disconnects the local operator session. Host backup/dispatcher maintenance stays outside the browser. No placeholder menu items, fake counters, new API endpoints, schema/dependencies or external-target permissions. Recent report window remains the existing 50. PDF/HTML/Excel/JUnit exports, cross-run findings and trend aggregation, regression suites and advanced settings remain later increments. CSS groups sidebar navigation with bounded desktop overflow and responsive wrapping. A late replay callback cannot change the active job in a different project.

Added real Chromium workspace_sections_acceptance.py (one test: seven destinations, actual persisted clean/defective form reports, graph and confirmed findings, selected report retention, exact downloaded JSON equality to API, responsive overflow, opening existing job, empty project, scope and next-run defaults, disconnect). Scoped prior graph-tab locator to Run details to avoid ambiguity with the new sidebar destination. Included new test in existing full forms dashboard step; no old checks removed; expected 273 script checks and one additional pytest case (previous expected 96, now 97). New focused Dashboard runner creates two real form-enabled jobs in a disposable project and runs the new test; expected five script checks and one pytest case, not full dashboard/dispatcher regression. No local Docker/PowerShell execution or frontend build by agent; source inspection only. Owner to run focused gate and review actual UI before closing M1; final full gate at milestone closure. No GitHub Actions, merge or release. Architectural ADR remains explicitly proposed pending formal closure approval.

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite Dashboard
```


## Validation provenance (new; local execution pending)

Full and non-Fingerprint focused scripts now write validation-evidence.json into their disposable artifact folder after successful assertions and before teardown. It records source SHA and dirty state at both endpoints, lock/build-input hashes, requested cold-build mode, tool versions, actual local image IDs, suite and script check count. Clean endpoint samples are not a signed build or proof against transient changes; cached/native dependencies and cleanup require independent evidence. Do not upload private artifact bundles indiscriminately. No count changes. The new instrumentation has not yet been executed on the Windows reference host.


## Offline dependency inventory — 2026-12-05

Implemented scripts/dependency_inventory.py: verifies the four adopted lock SHA-256 digests with LF normalization, inventories exact Python pins and wheel hashes, verifies npm root manifests, pinned package versions, official registry artifact origins and SHA-512 integrity fields; records declared npm licenses and unknown Python licenses. No runtime dependencies or network access. Local Python 3.13.5 executed `python -m unittest discover -s scripts -p 'test_dependency_inventory.py' -v`: four synthetic controls passed in 0.005s, covering malformed/duplicate pins, invalid SRI/origins, manifest mismatch, unknown licenses, digest tampering and CRLF normalization. Tested file Git blob hashes match committed code (9da128f897c5d44c5de58ca2674fa1d368970ada, 3dd29cabedf6abfaa312fc5001d10e021a308f5a). These are unit-level controls, not execution against the actual installed images. Real lock inventory run, current vulnerability advisories, Python distribution/license evidence, native package and browser inventory, backend lint/types and release review remain open. No user-host testing requested in this turn. No changes to target execution or runtime.

Offline operator commands (separate from M1 script check totals):

```bash
python -m unittest discover -s scripts -p 'test_dependency_inventory.py' -v
python scripts/dependency_inventory.py --output artifacts/dependency-inventory.json
```
