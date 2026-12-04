# Development progress

## Current baseline — 2026-12-04

Status: **M1 persistence, lifecycle and initial dashboard validated; authenticated PNG and graph gate passed as reported; TypeScript regression export passed; focused replay and warning regression gate passed 98 checks; persisted browser activity passed; configurable budgets passed 143 checks; fixture projects passed 159 checks; deterministic forms and third oracle passed 179 checks; form-specific regression export passed; focused form replay passed 197 checks; form evidence passed 202 checks; integral technical audit and professional UI redesign are required before M1 closure.** M0 functional acceptance (38 tests, maintainer-reported) reviewed and approved to proceed. No release or merge.

Existing repository baseline: initial commit `c29ac720d1b996bafc6b45fbf69b5e270865bca7`, README and MIT license. Preserve the license.

### Completed in planning

- Product scope and non-goals defined.
- Modular LLM-free architecture and Mermaid system/lifecycle diagrams documented.
- Safety model, trust boundaries, oracle and validation contracts defined.
- Milestones M0–M4 and measurable acceptance gates defined.

### Milestones

| Milestone | Status | Evidence |
| --- | --- | --- |
| M0 CLI autonomous demo | Functional gate passed — reviewed | I |
| M1 local MVP dashboard | Persistence/API, lifecycle and initial dashboard passed; PNG/graph and export gates passed; focused replay passed; browser activity passed; budget gate passed; project gate passed; form gate passed; form export passed; focused form replay passed; form evidence passed; integral technical and product UI gates open | I |
| M2 staging / regression | Not started | D |
| M3 continuous testing / integrations | Not started | D |
| M4 production readiness | Not started | D |

### Next action

Run the extended local acceptance script in [M1 validation](M1_VALIDATION.md). Maintainer reported 202 checks passed and explicitly rejected the current UI quality. See [M1 acceptance audit](M1_ACCEPTANCE_AUDIT.md). Next: validate the live browser cancellation gate, then test dispatcher interruption and recovery. Keep external targets disabled; do not run GitHub Actions.

### Open design decisions / limits

- Linux/Python 3.13 dependency version snapshot exists; hash/digest locking, package installation metadata and dedicated lint/static type checks are outstanding engineering tasks.
- Confirm enforced worker egress mechanism on supported local operating systems; external-target runs remain disabled until M2 safety gates pass.
- Fixture cancellation/cleanup checks passed in the reported run; no latency distribution or performance benchmark has been collected.
- No arbitrary business rules can be inferred from DOM; explicit oracles/contract configuration are required for such claims.
- The initial technology choices are proposed, subject to evidence-backed ADRs.

## M0 checkpoint — offline fixture

- Source: `backend/qaforge/demo.py`; tests: `backend/tests/test_demo.py`.
- Prior local validation: 9 tests passed, 3 states, 5 discovered link transitions, 1 confirmed seeded JavaScript error (2/2 replays), clean control with zero findings.
- Evidence: [M0_VALIDATION.md](M0_VALIDATION.md) records commands, environment and limitations. The browser could not navigate real HTTP in the validation environment; fixture documents were loaded directly. No worker-level egress or live navigation acceptance claimed.
- Publication: prototype published to `feature/m0-autonomous-engine` with maintainer authorization; `main` and `develop` remain at documentation baseline. No release or merge.


## M0 checkpoint — HTTP transport

- Implemented fixed local non-forwarding HTTP transport and real browser link-click/path-replay code; no arbitrary URLs accepted.
- Verified eleven new transport tests (HTTP 200/404, synthetic JS defect, exact scope, method/host/tunnel denial, request budget). Default suite: 20/20 passed.
- Explicit browser acceptance: 0/2 passed; both failed at initial navigation due to managed Chromium policy (ERR_BLOCKED_BY_ADMINISTRATOR). No real browser graph or HTTP defect confirmation claimed.
- Four source/test files published and blob hashes matched against the locally tested files. Details and rerun commands in M0_VALIDATION.md.
- Next: execute the browser acceptance suite in an authorized environment, diagnose any genuine implementation failures, add HTTP evidence and independent egress/hard cancellation tests, lock dependencies and CI. M0 remains partial; do not start M1 yet.


## M0 checkpoint — process supervision and CI

- Implemented Linux/POSIX deadline/cancellation supervisor, same-group process termination and atomic report envelope. Native Windows and detached descendants remain unsupported.
- Seven new supervisor tests passed; full default regression 27/27 in 17.41s. Initial timing-sensitive test was corrected with readiness evidence, not by weakening the signal assertion.
- Pinned Linux Python 3.13 dependency version snapshot; added two GitHub Actions jobs (normal browser and non-root network-none container). Six new file hashes verified. Docker unavailable locally. First workflow run 47300711690 was in progress at inspection; no CI success claimed.
- Next: inspect both CI job results, address actual failures, validate HTTP evidence and independent network containment and browser cleanup. M0 remains incomplete; no M1 or external targets. See M0_VALIDATION.md.


## M0 checkpoint — maintainer Docker acceptance

- Maintainer reported 27/27 regression tests (10.90s) and 2/2 real-browser acceptance tests (3.73s) in Docker Linux/Python 3.13.18 with the documented network-none invocation. Both fixture modes passed; one harmless pytest cache permission warning.
- Evidence is maintainer-reported, not independently captured; image digest and exact checkout not provided. See M0_VALIDATION.md.
- Next: persist HTTP screenshot/replay evidence, explicitly verify network containment and complete browser-process cleanup, inspect CI, then review M0 acceptance. No arbitrary target support or M1 approval yet.

## M0 checkpoint — CI failure diagnosis and gate correction

- GitHub Actions run 47302179565 (commit d6ad3d94422158bd1698d87b6556fb6c5c56d3c5): both jobs failed. Browser job stopped before pytest because ubuntu-latest resolved to Ubuntu 26.04, unsupported by Playwright 1.57.0. Isolated image built successfully; pytest reported 22 passed, 5 failed (Chromium TargetClosedError in offline fixture tests).
- Independently reproduced pytest selection behavior with a temporary directory containing test_a.py and explicit.py: `python -m pytest -q tests tests/explicit.py` collected only test_a.py (1 passed). The isolated CI invocation had the same selection pattern; HTTP acceptance was not counted in the 27-test result.
- Published 7ab89cd191463acd6aa54140c4e30e8a17ff0cde: pin both CI jobs to Ubuntu 24.04 and enable Playwright browser launch diagnostic logs in the isolated job. No sandbox, network or privilege restrictions removed.
- Published 58b659290709d1dcffd382f458f85f8275bd94f5: run regression and explicit HTTP acceptance separately in the Docker default command, even when either fails; return nonzero unless both succeed. Keep pytest cache disabled in the non-root image.
- CI run 47334322624 was in progress at inspection. No passing CI or fixed Chromium launch claimed. Local checkout via Git was unavailable (DNS resolution failed); Docker is unavailable in the agent environment. Do not equate configuration inspection with runtime validation.
- Next: inspect the new CI results and Chromium launch diagnostics; correct any remaining environmental incompatibility without weakening isolation. Then implement HTTP screenshot/replay evidence and explicit egress/browser-cleanup tests. M0 remains incomplete; no M1 or external targets.

## M0 checkpoint — local regression confirmed and HTTP evidence implemented

- Maintainer requested local Docker validation instead of GitHub Actions for M0 feature work. Commit 7580110 removes the feature branch from automatic push triggers; main/develop configuration is retained.
- Maintainer reported the corrected image default command: 27 regression tests passed in 11.56s and 2 explicit HTTP acceptance tests passed in 3.55s, no warning in supplied output. This validates the previous increment, not the new evidence implementation. Exact checkout/image digest not supplied.
- New increment records actual path, observed HTTP status, state fingerprint and two full-state replay comparisons; persists PNG evidence from the matching second replay in a unique per-run directory with relative path, size and SHA-256. Divergent/incomplete replays are not confirmed and have no saved screenshot. Capture failure is explicitly recorded. CLI defaults to report parent for artifacts; supervised runs retain evidence outside the temporary worker directory.
- Added/extended HTTP acceptance assertions for evidence, replay matching, clean control, incomplete reproduction, and supervised persistence. Expected suites: 27 regression + 4 HTTP acceptance on Linux, not yet executed for this increment. GitHub access verified; direct Git checkout unavailable due to DNS; no Docker available in agent environment. No GitHub Actions run requested.
- Next: maintainer executes the updated image locally. Then verify independent egress and actual Chromium process cleanup. No M1 or arbitrary targets.

## M0 checkpoint — supervised worker import regression

- Maintainer Docker result for the HTTP evidence increment: 27 regression tests passed (11.39s); HTTP acceptance 3 passed, 1 failed (4.10s). Direct screenshot/hash/replay, clean control and incomplete reproduction passed. Supervised persistence failed before Chromium launch: ModuleNotFoundError for qaforge in the fresh Python process.
- Root cause: pytest config adds backend to its own sys.path, not to the child process environment. Fix e688725 sets a source-root PYTHONPATH explicitly on the worker environment without modifying the parent environment.
- Added real subprocess import regression without inherited PYTHONPATH, and strengthened supervised browser acceptance to launch from an unrelated working directory without PYTHONPATH (aee3cbc, 6033e71).
- Minimal independent Python 3.13 subprocess reproducer passed in agent environment: import failed without PYTHONPATH and succeeded with an explicit source root. This is not a full repository or browser test. No Docker or Git checkout available in agent environment; no GitHub Actions requested.
- Next: maintainer rebuilds and runs both suites. Expected 28 regression + 4 HTTP acceptance, pending verification. M0 remains incomplete; independent egress and actual Chromium process cleanup remain pending.

## M0 checkpoint — evidence validated; isolated acceptance gates added

- Maintainer Docker result after worker import fix: 28 regression tests passed (11.73s), 4 HTTP acceptance tests passed (6.39s). This validates fixture evidence, replay, clean/incomplete controls and supervised persistence. Exact checkout/image digest not supplied; evidence is maintainer-reported.
- Extracted existing request policy into guard_request without changing allow/deny semantics. Proxy denied responses now include a fixed non-sensitive body to support observing HTTP 403 in Chromium.
- Added explicit Linux Docker acceptance suite: non-root/no capabilities/no-new-privileges and loopback-only network namespace with a reserved IPv4 route probe; reachable loopback trap positive control and independent actual browser request/proxy denial; live Chromium/Playwright process observation after successful run, in-flight cancellation, controlled observation failure and a hard supervisor deadline.
- The process probe observes actual live processes in a dedicated PID namespace, ignoring exited zombies reaped by Docker init. It does not establish a general cgroup cleanup guarantee. A supervisor cleanup failure is a real gate failure, not a skipped or passing result. No external service or arbitrary target is used.
- Docker default command now runs three explicit suites; expected 28 regression + 4 HTTP + 6 isolated tests. New gates have not yet been executed in Docker. No GitHub Actions requested. M0 stays partial pending local results; external targets remain disabled.
- Next: inspect local output and address any failed isolation/cleanup gates. Review M0 acceptance before starting M1.

## M0 checkpoint — functional acceptance passed, first review

- Maintainer reported the latest three-suite local Docker run: 28 regression tests passed (11.59s), 4 HTTP acceptance tests passed (6.61s), 6 isolated acceptance tests passed (9.88s). Total 38 passed; reported suite durations sum to 28.08s. No failures or skips in the supplied output. Branch head at receipt: 4f073009b32b0c0cfb73f6ffa1347aead32ce081; exact tested checkout and image digest not independently supplied.
- Functional M0 acceptance per IMPLEMENTATION_PLAN.md: documented CLI and Docker workflow, two seeded technical defects reproduced twice, clean control with zero findings, JSON and hashed PNG evidence, bounded exploration, independent browser/transport trap denial, loopback-only container and real Chromium cleanup after normal completion, cancellation, failure and deadline. Evidence level I, not actual-client or release acceptance.
- Outstanding engineering items: dedicated formatting/lint/static type checks, packaging metadata, artifact-hash and image-digest pinning, orphan artifact retention/cleanup, portability beyond the reference Linux container, and CI validation (not requested for this branch). The broader MVP requirements, form generation, third oracle, database, API, dashboard and export remain future work.
- Decision: stop at first user review as required by the roadmap. No M1 implementation, release, merge, or external target execution in this checkpoint. Do not equate 38 passing tests with complete security or arbitrary-site support.

## M1 checkpoint — persistent fixture results and local API

- Maintainer approved proceeding after the M0 review. Created feature/m1-local-mvp from cc9b37d72f00461d81daa63e59f9a3a4b27de33a; existing M0 branch unchanged.
- Implemented a versioned PostgreSQL migration, trusted local CLI import of completed supervised synthetic fixture reports, UUID idempotency/conflict checking, and token-protected FastAPI GET endpoints for run list, detail, graph and findings. The API does not launch browsers or accept arbitrary URLs/reports over HTTP. One local operator and fixed demo only.
- Added a separate control-plane image, Compose with PostgreSQL named volume and loopback-published API, and scripts/Test-M1.ps1. The script runs the 38 M0 regression/acceptance tests, creates two actual network-none fixture runs, imports them, checks access controls, graph, findings, screenshot hashes, idempotency and persistence across container recreation. The uniquely named disposable test database is removed at teardown; exported local reports/screenshots are retained.
- FastAPI, Uvicorn and psycopg direct version pins selected from published package versions; dependency installation, transitive/hash locking and runtime compatibility are pending local build. Docker, PowerShell and psycopg are unavailable in the agent environment; no M1 execution or passing test claim. No GitHub Actions requested.
- Limitations: no API start/cancel, project/user isolation, event stream, Redis/Celery, API artifact serving, frontend or automatic report transfer yet. Local CLI import trusts the operator and validates basic fixture shape, not general untrusted report redaction. PostgreSQL uses a local development owner role; dedicated least-privilege roles pending. Engineering backlog from M0 remains visible.
- Next: maintainer executes the PowerShell acceptance script; correct actual failures, then build durable run lifecycle and isolated worker dispatch.

## M1 checkpoint — persistence validated; durable lifecycle implemented

- Maintainer reported successful local Test-M1.ps1: 28 regression tests (11.74s), 4 HTTP acceptance (6.27s), 6 isolated acceptance (9.77s), plus all 26 M1 checks. Both images built and API/database healthy. Real defective and clean runs persisted (2 and 0 findings respectively), screenshots matched hashes, authentication and invalid/conflicting imports rejected, results survived container recreation. Disposable Compose resources removed; local artifacts retained. M1 evidence is maintainer-reported fixture integration, not production acceptance.
- Migration 002 adds durable fixture job states, monotonic events, idempotency keys, one active worker and fixed 120-second leases. PostgreSQL transactions/advisory locks serialize lifecycle transitions. Expired leases fail closed and block new dispatch until trusted operator verifies container removal. No automatic retry of uncertain jobs.
- Added authenticated job start/list/detail/cancel/events endpoints and trusted CLI claim/finish/recover. Completed job reports and final event commit in one transaction. Existing imported report API retained separately; job IDs map to report IDs on success.
- Added scripts/Invoke-M1Worker.ps1: one-job trusted host dispatcher, no Docker socket in API or worker; browser runs in separate network-none container with previous privilege and resource restrictions. Polls job state; removes container before acknowledging completion/cancellation. Actual PNGs remain in host artifacts. It does not expose arbitrary target or commands over HTTP.
- Extended Test-M1.ps1 with job lifecycle checks, two real dispatched browser runs, event replay, idempotency, cancellation state controls, lease expiry/recovery, and service recreation. Cancellation state control does not launch a browser; actual M0 browser cancellation was already validated. New M1 checks are unexecuted; no Actions run requested.
- Limitations: fixed demo and single local operator, manual host dispatcher invocation (no background service, Redis/Celery or dashboard yet), fixed lease without heartbeat, recovery is manual and trusts operator cleanup verification, no API artifact serving. Full project scopes and production roles remain pending. No new dependencies introduced.
- Next: maintainer reruns Test-M1.ps1. Address actual failures before next increment.

## M1 checkpoint — lifecycle validated; first dashboard implemented

- Maintainer reported all 54 extended M1 acceptance checks passed, including real defective and clean queued dispatch, cancellation transitions, exclusive claims, expired lease blocking/recovery, event cursor and service recreation. No failure in supplied checks; the latest pasted excerpt starts after the M0 test output, so no additional M0 timing/result claim is made for that run. Previous 38 M0 test pass remains recorded.
- Created React/TypeScript/Vite same-origin dashboard served by FastAPI in the local control-plane image. It uses authenticated real API data, keeps the token in memory, lists jobs and stored reports, queues/cancels fixture runs, polls job status and persisted incremental events, renders state/transition data, confirmed findings, replay paths and local PNG metadata. No mock data, no artifact serving, no arbitrary targets. TypeScript build runs during image build; direct npm versions pinned, lockfile/security audit pending.
- Added scripts/Start-M1.ps1, a foreground local host dispatcher loop and persistent Compose project, using gitignored local config with generated development credentials. Configuration and PostgreSQL volume survive stops. Local config is plaintext; restrict access, never share or commit it. The launcher is intentionally an operator-run process, not an unattended service. No Docker socket in API or browser; engine still network-none.
- Added backend/tests/dashboard_acceptance.py to the local acceptance script. It uses a separate sandboxed UI test browser on the internal test Compose network, not the autonomous engine. Checks wrong token, real stored graph/findings, event history, queued start/cancel, refresh and reauthentication, no browser token storage or page errors. Expected 54 existing checks plus the new UI gate (55 script checks); M0 regression suites remain unchanged. No new test has been executed by agent; no GitHub Actions.
- Next: maintainer executes Test-M1.ps1; after passing, Start-M1.ps1 provides a manual visual review of the dashboard. Remaining: automatic production-grade dispatcher/lease heartbeat, Redis/Celery decision, project scope model, streamed events, authenticated PNG delivery, form generator/export and broader MVP gates. Do not equate this slice with full M1.

## M1 checkpoint — manual dashboard review

- Maintainer screenshots show successful local token authentication and dashboard startup. A defective fixture job progressed queued -> running -> completed (15:07:26–15:07:33 local display time), with four states, seven verified transitions, two confirmed findings (HTTP 404 and JavaScript initialization failure), both matching 2/2 replays, and PNG metadata displayed.
- A clean fixture job progressed queued -> running -> completed (15:09:49–15:09:56 local display time), with four states, seven transitions and zero findings. Both reports appear in saved history.
- Manual visual start-to-result acceptance passed for both fixture modes. Automated dashboard acceptance, refresh/reauthentication and UI cancellation gate remain unconfirmed; request local Test-M1.ps1 output before advancing. No GitHub Actions run. No arbitrary targets or complete M1 claim.

## M1 checkpoint — dashboard validated; screenshot delivery and interactive graph

- Maintainer reported Test-M1.ps1 finished with 55 checks passed, including one real browser dashboard acceptance test in 4.27s. The log confirms persisted job state, event order/cursor, authentication, report import and container recreation. This supersedes the pending UI acceptance in the preceding checkpoint. Latest excerpt does not contain M0 timings; prior 38-test M0 evidence remains recorded.
- Migration 003 adds fixture_evidence keyed by run UUID and SHA-256, with bounded PostgreSQL BYTEA storage. Trusted host import checks report references, filename shape, PNG signature, byte length, digest and complete bundle; at most two PNGs per fixture run, 512 KiB per PNG and 2 MiB encoded input. HTTP only accepts run UUID/digest, never filesystem paths. Authenticated delivery rechecks SHA-256 and disables caching. No upload endpoint or new browser network permission.
- Dispatcher ingests evidence after successful report commit; the two transactions are separate. A completed report can precede its images. Import failure leaves local files and a warning; the UI shows absence and offers a retry. Existing reports are not automatically backfilled. The new React preview uses authenticated fetch and temporary object URLs, with cleanup; graph edges derive from the persisted transitions, node selection filters connections, and the original table remains available.
- Added clean/defective import checks, corrupt/unreferenced artifact rejection and two explicit UI/evidence pytest cases (image display, graph selection, protected PNG retrieval, SHA-256, missing run association). Expected 59 script checks; execution is pending maintainer results. No GitHub Actions. No new dependency or release.
- Remaining: full M1 acceptance, project/scope model, deterministic form generator, individual defect replay/export, live action events, artifact retention and recovery, dispatcher hardening and Redis/Celery/WebSocket decisions. Current API is a single-operator local prototype, not multi-tenant isolation.

## M1 checkpoint — manual evidence and graph review

- Maintainer supplied six dashboard screenshots from the new increment. Defective run cf170b11 completed in approximately five seconds (15:22:09–15:22:14 local UI time): four states, seven transitions, two confirmed findings, matching 2/2 replays for each. Both PNG previews rendered (Resource and Status), with displayed sizes 7808 and 7140 bytes and SHA-256 metadata. Download links are visible; actual download not established by screenshots.
- Clean run 1f4e0a8f completed in approximately five seconds (15:23:09–15:23:14): four states, seven transitions, zero findings, all four nodes HTTP 200. Defective graph highlights Resource and Status; both graphs show all seven observed transitions. Node selection/filtering not shown in these screenshots.
- Earlier reports remain visible alongside the new runs. Manual rendering review passed. This does not independently establish byte-level integrity, authentication denial, node interaction or download behavior; await the automated 59-check gate log and explicit download confirmation. No GitHub Actions, no merge. Screenshots reviewed in conversation, not uploaded to the public repository.

## M1 checkpoint — local test environment port conflict

- Maintainer reported Docker could not bind 127.0.0.1:18080 because it was already allocated. API startup failed; the temporary Compose project and volume were removed. The new 59-check acceptance gate was not reached.
- Test-M1.ps1 now defaults to port 18081 with optional -Port override, while Start-M1.ps1 retains 18080. Test workers use a uniquely tagged image, passed explicitly to Invoke-M1Worker.ps1 and removed at test cleanup. This avoids overwriting the local workspace's worker image tag. No changes to product behavior, browser sandbox or network policy.
- Pending maintainer rerun. No CI execution or merge.

## M1 checkpoint — evidence gate passed; individual regression export

- Maintainer confirmed all checks passed after the test port/image separation. Expected previous gate: 59 script checks. Exact console output, timings and checkout not supplied; record as maintainer-reported pass, not independent evidence. Manual review had already shown PNG previews and graph rendering.
- Added deterministic TypeScript Playwright Test export from a persisted confirmed finding. Export validates fixed fixture oracle, known URLs, observed verified click path, state association and two matching replay records. A fixed source template asserts healthy HTTP status and absence of uncaught page errors, not the presence of the defect. No arbitrary target or selector input.
- Authenticated per-finding GET endpoint serves a downloadable .spec.ts. The UI provides a button for confirmed findings. No API execution of generated source or individual replay job yet.
- Added optional export-tests Docker build stage with Node 22 and @playwright/test pinned to 1.57.0, matching existing Python browser version. Default M0 worker image remains without these dependencies. Local export acceptance generates both real fixture findings and runs the generated tests against clean and defective fixture proxies in a separate network-none non-root container. Clean tests must pass; defective tests must fail at the intended healthy oracle (404 or seeded page error), not at infrastructure setup. Invalid/unconfirmed/unverified export paths are rejected. Dashboard suite checks API authentication/association, deterministic source, and actual TS/PNG downloads in the UI test browser.
- Expected next local gate: 38 M0 pytest tests, 60 script checks including 3 dashboard/API and 2 export pytest cases. New tests have not executed; no GitHub Actions. Node/image compatibility, transitive package locks and actual runtime results pending. Export scope is synthetic fixture only; downloaded source requires the matching local proxy/test environment. Next after acceptance: per-finding replay workflow and project/scope/form generation.

## M1 checkpoint — export gate passed; focused replay

- Maintainer supplied the final line "M1 acceptance: 60 checks passed." This closes the previous export gate as maintainer-reported integration evidence. No detailed timings, checkout or image digest supplied.
- Migration 004 extends the existing durable job model with source run/state IDs, validated replay plan and replay result. The authenticated endpoint POST /api/v1/runs/{run_id}/findings/{state_id}/replay accepts only clean/defective fixture mode and a UUID idempotency key. It uses the same fixed-fixture finding/path validation as export, existing exclusive leases, cancellation and event history.
- The dispatcher forwards the recorded allowlisted steps to the existing supervised network-none browser. Worker visits only that path twice in fresh contexts; no BFS expansion. Completion validates the envelope, source path, mode, action count and two observations and atomically stores reproduced/not_observed/diverged outcome. Original full report stays unchanged; replay jobs do not produce new full-run rows or PNG captures. The raw replay report remains locally exported.
- UI Replay finding queues a focused job, displays both observations and outcome. Not observed is not a general fix claim. Added real UI queue/cancel and API scope controls plus four actual isolated replay jobs (two defect paths x two modes), idempotency, exact path/action count, source digest preservation and persistence after service recreation.
- Expected gate: 94 script checks (60 existing + 28 for four replay jobs + 6 persistence/source checks), four dashboard/API pytest tests and two export pytest tests. Existing 38 M0 regression/acceptance tests retained. New gate not executed by agent; no GitHub Actions. No new dependencies. Restart local launcher after pulling updated code so API/dispatcher/worker agree on migration and replay protocol.
- Remaining: full M1 acceptance, project/scope model, deterministic form generator and third oracle, live action events, budget controls, retention and scheduler hardening.

## M1 checkpoint — focused replay functional pass; dispatcher warning correction

- Maintainer local output: 94 script checks passed. Export acceptance: two pytest tests passed in 7.95s. Four actual focused replays completed (HTTP 404 and JavaScript initialization error, each against defective and clean modes), returning reproduced and not_observed respectively. Each used four navigation actions and two observations, retained the recorded path and event sequence/cursor, preserved the source report digest and run count, and survived service recreation. No independent execution by agent.
- All four replay completions incorrectly attempted PNG import, yielding "Evidence import rejected or database unavailable" and a dispatcher warning. Focused replay has no full fixture_runs row or PNG bundle by design. Functional outcome persistence passed but this integration defect must be corrected before closing the increment.
- Dispatcher now guards evidence import by completed full-run status, absence of replay plan and absence of source run ID. Full exploration evidence import remains unchanged. Added CmdletBinding and strict WarningAction Stop on each of the four replay acceptance invocations, with an explicit check after each warning-free invocation. A repeated warning now fails the acceptance gate. Expected total 98 checks; correction has not yet been executed locally.
- Next: maintainer pulls and reruns Test-M1.ps1. Require 98 checks passed and no replay PNG-import warning. Then continue M1. No GitHub Actions, merge, or external targets. No new dependencies.

## M1 checkpoint — replay warning gate passed; persisted browser activity

- Maintainer supplied the final line "M1 acceptance: 98 checks passed." The four strict warning checks close the previous dispatcher issue. Detailed output, timings and checkout were not supplied for this rerun.
- Migration 005 adds a separate bounded activity stream for each job. The actual browser worker emits structured stdout events for navigation, verified responses, state discovery, anomaly detection, reproduction attempts/observations, finding confirmation/divergence and worker completion. Optional telemetry preserves the existing offline fixture test workflow. No page text, arbitrary error strings, credentials or outside URLs are included.
- Trusted dispatcher polls Docker logs, relays validated activity prefixes through a local CLI with its current lease token and checks for a successful terminal event before committing successful reports. PostgreSQL rejects stale leases, invalid scope, gaps, changed history and out-of-order action counts. Exact repeated prefixes are idempotent. Maximum 400 events and 256 KiB input per batch. Browser remains network-none; no direct API or database access.
- Authenticated GET /api/v1/jobs/{id}/activity?after=N returns up to 100 records; dashboard polls independently and shows actual events, received timestamps and action counters. Old jobs have no activity backfill. Cancellation or forced termination can leave a partial stream; lifecycle state remains authoritative. This is near-real-time REST polling, not a WebSocket stream or live video.
- Acceptance adds 19 script checks (seven full/clean job activity checks, eight focused replay checks and four persistence checks), plus UI rendering and authenticated API coverage in the existing explicit dashboard suite. Expected 117 script checks; five dashboard/API pytest cases, two export pytest cases and existing M0 tests. Tests compare activity to actual report actions/findings and check timestamps, cursor, stale terminal write rejection and persistence. Strict ingestion failures prevent a successful report commit. New increment not executed locally by agent; no GitHub Actions.
- Next: maintainer pulls and reruns Test-M1.ps1, then restarts local launcher to review activity on new jobs. M1 remaining: project/scope model, configurable budgets, form generation, third oracle, hardening and integral acceptance.

## M1 checkpoint — activity gate passed; configurable budgets

- Maintainer confirmed all checks passed for the previous 117-check activity gate. Detailed output, timings, image digest and checkout were not supplied. Record as maintainer-reported acceptance, not independent evidence.
- Migration 006 persists four immutable per-job limits: actions 1–60, discovered states 1–10, intercepted requests 1–100, and supervisor seconds 1–45. Defaults preserve the reference fixture. Strict integer API validation, database range checks and idempotency comparison prevent invalid or silently changed settings. The dashboard exposes limits on full exploration jobs; focused replay uses defaults in the UI and accepts the same bounded fields via API.
- Host dispatcher passes stored limits to the supervisor and browser worker; the existing action/state/request guards remain active. Activity ingestion and final report validation check action/count bounds. Timeout is supervised independently of the worker; cleanup/container overhead is outside the configured worker time budget. No increase to the hard caps, lease duration or network permissions.
- Dispatcher now preserves supervised nonzero-exit envelopes locally. Genuine budget exhaustion becomes failed with failure_code budget_exhausted, without creating a successful fixture_runs record. Partial activity remains persisted. Other worker failure is not a successful run. No partial graph/finding display from local envelopes; old reports are unchanged.
- Added 26 script checks (four limit-exhaustion cases x five checks, two queue/default checks and four persistence checks), API strict-value/idempotency test and dashboard control acceptance. Expected 143 script checks, six dashboard/API pytest cases, two export pytest cases, existing 38 M0 tests. Actual local execution pending; timing threshold may need verification on the reference host. No GitHub Actions, dependencies or merge.
- Next: local budget gate, then project/scope model and deterministic form generation. External targets remain disabled.

## M1 checkpoint — budget gate passed; persistent fixture projects

- Maintainer supplied "M1 acceptance: 143 checks passed." and two dashboard screenshots. Detailed console output and timings were not supplied for this gate.
- Migration 007 creates fixture_projects and assigns every existing job and report to the reserved Default fixture project without changing report content or digest. Named projects persist default execution limits, a fixed scope version and a unique case-insensitive name. Creation is idempotent by UUID request key. No update/delete or external target entry point is implemented.
- Project scope is derived from the same fixed fixture allowlist: exact synthetic origin, four routes, GET only. All projects still run the same independently enforced network-none worker. Project grouping is not a tenant authorization boundary; the existing single operator token can access all projects.
- Job creation inherits selected project defaults when fields are omitted, stores effective limits and project ID, and includes project ID in idempotency comparison. Reports inherit the job project; focused replays inherit the source report project and reject an explicitly mismatched project. Existing API callers and trusted imports retain the default project.
- Authenticated project list/detail/create and optional project filters on jobs/runs; React creates and selects projects, shows fixed scope, restores project defaults, and filters history. Project defaults are immutable; per-run overrides remain bounded by the existing global hard caps.
- Added 16 script checks covering real project execution, replay inheritance, filters, scope, idempotency, authentication and service recreation. Added API negative cases for external scope, write methods, invalid settings, unknown project and mismatched replay; UI creates and switches projects. Expected 159 script checks, seven dashboard/API pytest cases and two export pytest cases, plus existing 38 M0 tests. New gate not executed by agent. No dependencies, GitHub Actions, merge or external targets.
- Next: local project acceptance, deterministic form generator and explicit contract oracle, then full M1 acceptance.

## M1 checkpoint — project gate passed; deterministic form testing

- Maintainer supplied "M1 acceptance: 159 checks passed." No detailed console output, timings or checkout supplied for this gate.
- Migration 008 adds an explicit immutable http-demo-form-v1 project scope, retaining all prior http-demo-v1 projects and read-only defaults. The only approved write is a stateless POST to the fixed synthetic /form-submit route. No external targets, persistent mutations, identity data, arbitrary payloads or additional dependencies.
- Approved form schema is read from the actual catalog DOM. The deterministic generator covers required, invalid email, below minimum, at minimum, at maximum and reserved conflict cases. Unknown schema, ambiguous controls, mismatched actions and out-of-scope requests are blocked. The browser request guard checks the exact authorized case, one navigation POST per context, and the independent non-forwarding fixture proxy verifies exact route, method, content type, bounded body and finite synthetic payload allowlist. Fresh contexts and a stateless endpoint provide reset semantics.
- Contract expects HTTP 400,400,400,200,200,409. The actual fixture server validates inputs independently and seeds HTTP 500 for the valid minimum-length case in defective mode. Unexpected observations are repeated twice and classified confirmed only for two matching replays; divergent observations are not confirmed. Form results and bounded transport audit persist inside the full report; API /runs/{id}/forms and dashboard show actual statuses, counts and replay observations. Existing navigation graph, findings, PNGs, export and focused replay remain separate. Combined dashboard count is expected to be three in Defective and zero in Clean.
- Added 20 script checks (two scope controls, seven per mode, two persistence checks and two explicit pytest suite gates). New form-policy suite has four cases, form-dashboard suite one actual-browser case. Existing suites retained. Expected 179 script checks. No independent execution by agent; scope and runtime compatibility are pending local validation.
- Limitations: fixed form contract only; browser server-validation submission uses an explicit fixture-only formnovalidate button; upper-bound overflow case is not separately generated, at-max is covered. Form findings do not yet have individual PNG, export or focused replay controls. The form suite shares existing hard budgets. Do not equate this slice with full M1. Remaining M1 review includes form-specific replay/export, complete acceptance requirements and infrastructure/security backlog. No GitHub Actions or merge.

## M1 checkpoint — form gate passed; form-specific regression export

- Maintainer supplied "M1 acceptance: 179 checks passed." Detailed console output, exact checkout and timings were not supplied. Record as maintainer-reported acceptance of the prior scoped form generator and third contract oracle; not an independent run by the agent.
- Added deterministic form regression source from persisted confirmed contract cases only. The exporter validates the entire recorded suite and transport POST count, rejects unconfirmed/missing cases, and derives synthetic values and expected HTTP status from the fixed contract rather than arbitrary report input. The generated test verifies the exact approved DOM form schema, fills the two approved controls, authorizes a single exact navigation POST with bounded matching payload, blocks WebSockets and all other routes/methods, and asserts the healthy contract response.
- Authenticated GET /api/v1/runs/{run_id}/forms/{case_id}/regression and UI Export form Playwright test download the TypeScript source for confirmed cases. Existing navigation exports remain unchanged. No execution of downloaded source by API.
- Isolated export suite expanded from two to four pytest cases: actual generated form TypeScript must pass clean mode and fail defective mode at the HTTP contract oracle (500 instead of 200), with one accepted POST and no denied/budget-denied proxy requests in each run. Negative tests reject passing/unknown cases, nonmatching reproduction and inconsistent audit. Form dashboard acceptance now checks actual file download, source equality, authentication and missing/unconfirmed case rejection.
- Expected script count remains 179: existing script suite checks aggregate pytest cases, and the added cases are inside existing suites. The detailed export pytest count increases from two to four. No new gate has been executed locally by the agent.
- Remaining: form-specific focused replay and PNG evidence, integral M1 review against REQUIREMENTS and VALIDATION_PLAN (including same-route state transition, redaction canaries, live cancellation evidence, transport/locking and engineering backlog). No release, external targets, new dependencies or GitHub Actions.

## M1 checkpoint — full form export acceptance; focused form replay

- Maintainer supplied full local Test-M1.ps1 log for commit 95ad46e on 2026-12-04: 179 script checks passed. Pytest: 28 regression (11.16s), 4 HTTP (6.28s), 6 isolation (9.88s), 7 dashboard/API (7.53s), 4 export (18.88s), 4 form policy (0.22s), 1 form dashboard (1.87s); 54 pytest cases in total, included in aggregate script gates. Node driver emitted EPIPE during the deliberate one-second deadline test; supervisor classified budget_exhausted, no success report was created, the next job completed and the test project was removed. Likely a process teardown race; exact cause not established, not fixed or suppressed. Track shutdown diagnostics for integral M1 review.
- Focused form replay reuses the durable job queue, exclusive lease, cancellation, project budget and source association. Source identity is namespaced as form:<case-id> in existing source_state_id; no new migration. The dedicated authenticated POST /api/v1/runs/{run_id}/forms/{case_id}/replay accepts only confirmed cases from a form-enabled source project; mismatched project, unconfirmed case, arbitrary input and navigation-endpoint aliases are rejected. The plan is derived from the validated fixed contract.
- Worker selects only that case, executes two fresh browser contexts through the existing independent request/proxy guards, and does not explore navigation or run other cases. Completion validates exact case, two observations, eight browser actions and two accepted POSTs with zero denials; reproduced/not_observed/diverged is committed atomically with the terminal event. Raw envelope is retained locally, original full report is unchanged, and no new full report or PNG is produced. Form telemetry is enabled only for full form runs or scoped form replays.
- Dashboard exposes Replay form finding and displays original/expected HTTP and two actual responses. Existing navigation replay/export behavior remains unchanged.
- Added 18 script checks (seven per mode, two source/report controls, two persistence controls), expanded real form dashboard acceptance for queue/cancel, completed result display and negative API scope. Expected 197 script checks, 54 pytest cases. Not run by agent. No new dependencies, GitHub Actions, merge or external targets. Remaining: form PNG evidence, same-route state transition, redaction canaries, live cancellation evidence, shutdown diagnostics and remaining infrastructure/engineering gates before release review.

## M1 checkpoint — focused form replay passed; form screenshot evidence

- Maintainer supplied "M1 acceptance: 197 checks passed." No detailed log or timings supplied for this gate. The previous full 179-check log at 95ad46e remains recorded; EPIPE shutdown diagnostics are unresolved.
- New full form-enabled jobs capture the actual response page after the second matching-status reproduction, retaining an image only if the case is confirmed by both replays. The synthetic response shows its HTTP status but does not echo form inputs. A capture failure is represented by explicit evidence omission; no synthetic image is fabricated. One form PNG maximum per run, 512 KiB per image; combined bundle maximum three PNGs and 3 MiB encoded input. Focused jobs still produce no PNGs. No new migration.
- Form case metadata validates confirmed classification, replay index, exact digest-based filename, size and SHA-256 shape. Legacy form case metadata remains accepted. The trusted importer includes form references and verifies the entire evidence bundle against the persisted report; existing authenticated PNG route and database storage are reused. The dashboard adds Form evidence preview/download and omission text. Report completion and evidence import remain separate transactions.
- Added five script checks for second-replay association, local hash/length, rejection of incomplete bundle, successful complete reimport, and absence of clean-case PNGs. Expanded form-policy suite with one metadata validation case and form-dashboard acceptance with authenticated retrieval, cross-run denial, actual image rendering and byte-identical download after service recreation. Expected 202 script checks, 55 pytest cases. No execution by agent. No new dependencies, GitHub Actions, merge or external targets.
- Next: validate this gate locally, then perform integral M1 requirements review. Remaining items include same-route state transition, redaction canaries, real in-flight cancellation, shutdown diagnostics, infrastructure/locking/reproducibility backlog. Do not mark the milestone or release complete based only on the functional feature list.

## M1 checkpoint — 202-check functional gate and integral review

- Maintainer supplied "M1 acceptance: 202 checks passed." for form screenshot evidence. Individual pytest output, exact local checkout and timings not supplied; expected suite contains 55 pytest cases. Last detailed log remains 95ad46e (179 checks, 54 pytest cases).
- Maintainer explicitly rejected the current dashboard's visual/product quality. No release or milestone closure without a professional working UI and explicit visual approval. Automated functional acceptance is necessary but insufficient.
- [M1_ACCEPTANCE_AUDIT.md](M1_ACCEPTANCE_AUDIT.md) maps FR-01–07, original technical acceptance gaps, unresolved architecture decision and proposed product redesign acceptance. No implementation changes or new runtime validation in this checkpoint.
- Next: redesign the UI against the existing API in a bounded slice; preserve every validated workflow. Address technical blockers separately. No release tag, merge, M2 or GitHub Actions.

## M1 checkpoint — product UI iteration 1

- First product UI iteration: light neutral canvas, restrained blue accents, semantic status colors, persistent project context, sidebar navigation, Overview, Projects, Test runs and dedicated New run views. Run investigation separates Activity, Findings & tests, State explorer and Replay result. Job history supports search and status filtering. Form finding actions/evidence are outside the case table. Existing API, auth, budgets, replay/export, and persistence contracts unchanged. No mock data or added dependencies.
- Maintainer requested a professional, elegant visual direction inspired by enterprise tools such as Atlassian, without copying their design. This iteration uses QAForge-specific tokens and layout. English UI retained.
- Browser tests updated for actual navigation, filters, existing flows, and responsive overflow controls. Expected existing 202 script checks and 55 pytest cases; no local execution by agent. Visual approval pending. Project-wide finding/regression catalogues, further visual polish, detailed accessibility validation and technical audit gaps remain open.
- No backend changes, GitHub Actions, merges or release.

## M1 checkpoint — product UI iteration 2

- Second product UI iteration — execution workspace. Maintainer accepted the general light color direction and organization in local screenshots, but requested replacing the flat Event timeline and Robot activity lists with interactive pipeline nodes. Run progress now displays actual persisted lifecycle records, an unrecorded outcome placeholder while nonterminal, selected record reason/timestamp and expandable technical records. Execution flow groups consecutive observed browser events at operation starts (navigation, replay attempt, form submission, terminal worker event), renders connected selectable cards and exposes exact chronological output, HTTP observations, action counters and receipt times. Follow latest tracks incoming batches; previous/next and first-signal navigation permit inspection without automatic selection changes. Raw activity stream remains available with a signal filter. Completed runs can open recorded findings/replay results from relevant nodes. No fabricated progress percentages, timings, evidence links or inferred causal graph. The selected node describes observed chronological records, not an exact real-time browser position; no backend changes or new dependencies.
- Existing dashboard acceptance now verifies lifecycle-node selection, real 404 node output, first signal, follow latest, signal filtering, queued cancellation without a fabricated worker step, and responsive overflow at 1440/1024/390 CSS pixels. Form dashboard acceptance selects actual 500 and expected 409 submission nodes. Expected 202 script checks and 55 pytest cases; aggregate counts unchanged. Local acceptance not run by agent.
- Product approval is still pending. Exact per-operation duration, per-node screenshots, precise causal edges and case identity in telemetry are not exposed by the current protocol. Existing findings/evidence and state explorer remain separate. No GitHub Actions, merge or release.

## M1 checkpoint — same-route semantic discovery

- Maintainer reviewed actual local light-layout and interactive-pipeline screenshots positively and authorized continuing in that visual direction. No new complete console log was supplied; the last reported 202-check result predates both UI iterations. Final product approval remains open.
- Same-route semantic discovery slice: a fixed catalog dialog is now opened by a real, explicitly authorized button click. The worker verifies a unique approved DOM control and closed-to-open dialog state, retains the same URL with a distinct versioned semantic identity, and records a typed open_dialog edge. The browser guard blocks requests during the semantic operation; no new network permission or POST is introduced. One extra action and state count against the existing budgets. New full fixture runs expect five states and eight transitions (four URL states/seven navigation edges plus one dialog state/edge); prior reports remain readable/importable with their original four/seven graph. Focused replay paths do not execute dialog discovery. Full job commits require the new semantic version. The State explorer shows the extra node/edge and source document status; Execution flow shows Opening dialog / Dialog opened (same URL) without inventing a network response. Existing light design is retained.
- HTTP browser suite expands from four to seven pytest cases: verifies the real semantic edge and identity in both modes, state-budget exhaustion before/after opening, legacy graph compatibility, tampered semantic report rejection, and rejection of altered/duplicate controls before clicking. Script adds three checks for persisted same-route edges and telemetry; existing browser UI tests inspect the real dialog node and trace output. Expected 205 script checks and 58 pytest cases; not executed by agent.
- Scope remains fixed fixture only; general semantic control discovery, closed-loop modal close/replay, persisted unexplored frontier, redaction canaries, actual in-flight cancellation, shutdown diagnostics and remaining engineering gates are not complete. Existing hard caps remain unchanged; full form-enabled defective run is expected to consume the full 60-action cap (previous 59 plus one). No dependency, GitHub Actions, merge or release.
- Product planning: maintainer also confirmed professional reporting is desired. Preserve the existing visual system for later Reports views (executive, execution, defect, coverage, regression); proposed PDF/HTML/Excel/JUnit formats remain future work, no mock data or premature UI entries.

## M1 checkpoint — navigation frontier

- Navigation frontier increment: record the active/pending authorized navigation paths and any pending approved catalog dialog action, with observed state and verified transition counts. Full runs include a completed navigation frontier in the persisted graph response. Migration 009 stores a bounded validated summary on budget-exhausted full jobs when the worker returns one, without creating a successful fixture_runs record. The summary is committed atomically with the terminal job status. If the supervisor terminates before a worker report is available, the frontier is unknown; no guessed pending tasks. Focused replay is excluded. Historical graphs remain readable. The UI shows the recorded frontier in State explorer and partial Activity results. This is navigation work only, not a resumable checkpoint, pending form cases, defect replay work or a coverage percentage.
- Expected 213 script checks (205 + 8) and the existing 58 pytest cases, with expanded semantic and form-dashboard acceptance. Added checks cover empty completed frontiers, persisted partial summaries for action/state/request limits and survival after recreation; existing UI test inspects the actual max-states=1 job. Maintainer reported the previous semantic discovery suite passed; detailed counts and checkout not provided. New frontier gate not executed by agent. No dependencies, GitHub Actions, merge or external targets.
- Remaining: redaction, real in-flight cancellation, shutdown diagnostics, engineering gates and integral product approval. General semantic discovery and resumable exploration are not implemented.

## M1 checkpoint — fixture observation minimization

- Observation minimization increment: versioned fixture-observation-v1 accepts only the known headings, exact scoped links (including the fixed denial trap) and known static JavaScript oracle. Unknown links are omitted with a generic denial; unknown headings/errors fail closed without persisting raw values. Exception messages become fixed diagnostic categories. Actual PNG capture is permitted only for an independently specified static evidence document; unexpected markup causes explicit omission, not a fabricated/redacted image. Form response screenshots follow the same policy. Completed worker envelopes are validated against a bounded field vocabulary before job commit or trusted import; legacy report imports retain their digest but must satisfy the vocabulary. Existing persisted reports are not rewritten. API validation responses no longer echo submitted values. No new dependencies, network permissions or database migration.
- Maintainer reported the prior 213-check frontier gate passed; detailed log/checkout not provided. Expected new gate: 215 script checks and 63 pytest cases (four isolated observation controls and one additional dashboard/API case). Browser tests verify visible synthetic canaries, omitted unsafe navigation/form images, preserved legitimate defect and export output, unknown heading/error/exception fail-closed behavior, captured Python output and schema rejection; script checks reject a modified report before persistence. API tests assert 422 bodies do not echo canary values. Local execution pending. This is a fixed-fixture output policy, not general PII detection or proof of arbitrary active-page screenshot safety, driver/subprocess log sanitization, historical-data remediation or protection of arbitrary operator-supplied project names. Further M2 privacy/security gates remain required.
- Next: actual API-to-dispatcher cancellation during a live browser job, including measured stop time; then shutdown diagnostics, remaining threat controls and engineering gates. No GitHub Actions, merge or release.

## M1 checkpoint — live browser cancellation

- Live cancellation acceptance: a separate Docker build target live-cancel-tests installs a test-only sitecustomize hook that pauses the actual worker for 20 seconds after its first verified synthetic form response, with a live Chromium context. The production runtime target does not activate this hook. The disposable acceptance project queues a real form-enabled job and a successor, launches the existing dispatcher in a temporary PowerShell job, requires a persisted form_submitted event and a live Chromium process from Docker top, then requests cancellation via the real API. Host monotonic timing starts before the cancellation POST and ends only after Docker confirms the exact container is absent and the API confirms cancelled. The gate requires less than five seconds, the durable queued/running/cancelling/cancelled timeline, no successful report, and successful successor execution using the unmodified worker with six passing form cases. A local live-cancellation.json records the measured outcome. The dashboard explicitly distinguishes stop requested from confirmed cancellation; expanded browser acceptance inspects the actual cancelled execution and its retained form activity. The existing production dispatcher cancellation mechanism is unchanged.
- Maintainer reported 'M1 acceptance: 215 checks passed.' for observation minimization; detailed log, timings and checkout not supplied. New expected gate: 226 script checks (215 + 11), with the existing 63 pytest cases and expanded dashboard assertions. No local execution by agent. This measures a controlled active browser after a real form response, not every possible cancellation race or a guarantee of zero actions between a cancel request and the next dispatcher poll. The live cancellation request is API-driven; existing browser tests exercise the Cancel job button separately. Forced dispatcher loss, shutdown EPIPE diagnostics, broader threat/resource tests and engineering gates remain open. No new runtime dependency, network permission, migration, GitHub Actions, merge or release.
- Next: verify this gate, then exercise dispatcher loss and explicit recovery of an interrupted form job. Preserve the approved light UI direction. No release without integral review.

## M1 checkpoint — dispatcher interruption recovery

- User provided the missing evidence for the prior live-browser cancellation gate: `M1 acceptance: 226 checks passed.` The prior cancellation implementation is therefore independently acknowledged as passed, while exact checkout, detailed pytest timings and the measured cancellation file were not supplied in this session.
- Independent audit found that an unexpected dispatcher loss left a `running` job until lease expiry, then blocked the entire queue behind `lease_expired` until manual per-job cleanup. Recovery is now a host-side reconciliation step executed before claim: it enumerates expired leases, removes and verifies absence of only each exact `qaforge-job-<uuid>` container, durably acknowledges cleanup idempotently and leaves the interrupted job terminal as `lease_expired_recovered`; it never retries the job or its potentially mutating actions.
- The real acceptance control forcibly terminates a PowerShell dispatcher while the test-only paused worker has a live Chromium process and persisted `form_submitted` activity. It verifies orphan presence, `running` to `failed/lease_expired`, verified container removal, unchanged persisted activity, no successful report, idempotent recovery, durable event history and one clean successor form run.
- Local command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1`. Result on 2026-12-04: `M1 acceptance: 241 checks passed.` Explicit pytest suites: 28 passed in 11.39s; HTTP 7 passed in 11.95s; isolated 6 passed in 10.72s; export 4 passed in 22.67s; form policy 5 passed in 0.33s; dashboard 8 passed in 8.71s; form dashboard 1 passed in 5.61s. The one-second budget case still emits the known Playwright Node EPIPE diagnostic during forced supervisor teardown, but is classified `budget_exhausted` with no success report and the queue continues. No M1/M2 release claim.
- Evidence level I on a disposable isolated fixture project. Scope: one foreground dispatcher, exact Docker-container orphan cleanup and no blind retry. Recovery cannot prove the target-side effects of an interrupted external mutable operation; M2 must retain reset/review semantics and must not rely on this fixture-only reconciliation.

## Handoff — 2026-12-04 dispatcher recovery

- Milestone/status: M1, dispatcher-loss recovery implemented and locally validated; M1 remains open.
- Workflow delivered: restart dispatcher, reconcile verified orphan containers, retain interrupted execution as failed, continue queued work.
- Files/modules changed: `backend/qaforge/m1_jobs.py`, `scripts/Invoke-M1Worker.ps1`, `scripts/Test-M1.ps1`.
- Security/residuals: no retry of mutable jobs, exact container-name cleanup, lease-gated DB acknowledgement; EPIPE shutdown diagnostic and production external recovery remain open.
- Working tree/push: local branch `feature/m1-dispatcher-recovery`; no push, merge, release or external-target execution.
- Next smallest step: investigate Playwright shutdown EPIPE without suppressing the diagnostic or weakening deadline behavior.

# Handoff template (append at each functional checkpoint)

- Date, local commit, milestone and status:
- User workflow delivered:
- Files/modules changed:
- Exact test commands and observed results (including skips/failures):
- Evidence level (D/U/I/C/R), environment, fixture/build and seed:
- Security controls tested and residual risks:
- Remaining work / blockers:
- Next smallest executable step:
- Working tree and push status:

Keep this document concise. Do not count unexecuted tests as passed or use documentation as implementation evidence.
