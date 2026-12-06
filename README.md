# QAForge

**Autonomous testing. Deterministic intelligence. No LLM required.**

QAForge is a local-first autonomous QA platform that explores web applications, observes their state, detects reproducible technical defects and preserves evidence using deterministic algorithms. It requires no AI provider, model API keys or token billing at runtime.

> **Development status — M2 controlled development (2026-12-06).** M1 formal closure pending. Owner TargetLifecycleBatch, TestLibrary, TestSuites, TestRegressions, ApiStatusContracts, ApiJsonContracts, ApiJsonJobs and ApiSavedContracts accepted. Schema 19 unchanged; 48 new local bounded scalar assertion tests passed, native ApiScalarAssertions gate pending. Public execution disabled. Persistent installation must not be upgraded before disposable validation and an independently verified backup.

## Quick start

Reference environment: Windows, Git Bash or PowerShell, Docker Desktop with Linux containers and Docker Compose supporting `up --wait`. Port 18080 must be available. Internet access is needed during dependency/image builds, not for autonomous browser execution.

For a new checkout:

```bash
git clone --branch feature/m2-environments https://github.com/adriangrana/QAForge.git
cd QAForge
```

For an existing checkout on the M2 development branch, use `git pull`. **Do not start this branch against an existing persistent M1 workspace until the disposable migration/backup gates pass and a verified pre-upgrade backup exists.** M1 remains separately available on feature/m1-dispatcher-recovery.

Start the application from Git Bash:

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Start-M1.ps1
```

Or from PowerShell:

```powershell
.\scripts\Start-M1.ps1
```

1. Open [http://127.0.0.1:18080/](http://127.0.0.1:18080/).
2. Enter the operator token printed by the launcher.
3. Select a project in the top bar, or create one in **Projects**. Use **+ New run** to choose mode and execution limits, then select **Start job**.
4. In **Test runs**, select a job. **Activity** shows the lifecycle and real robot telemetry; completed runs expose **Findings & tests** and **State explorer**, or **Replay result** for focused jobs.
5. Expand **Reproduction path and evidence**. New runs should show authenticated PNG previews after evidence ingestion; select graph nodes to filter their transitions.

6. For a confirmed defect, select **Export Playwright test** to download its generated `.spec.ts` source. These fixture-only tests require the local fixture proxy and Playwright Test harness; they are not yet a general external-site export.

7. For focused replay, select the fixture mode beside **Replay finding** and queue the original observed path. A separate job shows two fresh observations and `reproduced`, `not_observed` or `diverged`.

Keep the launcher terminal open: it runs the trusted host dispatcher. Stop with Ctrl+C. The local database volume and generated credentials survive normal stops. The token is held only in browser memory; reconnect after refreshing.

**Do not share the token or commit** `artifacts/m1-local/local-config.json`. This gitignored file holds plaintext development credentials and must be kept private with its matching database volume.

### Expected controlled-demo results

| Fixture mode | Discovered states | Verified transitions | Confirmed findings |
| --- | ---: | ---: | ---: |
| Defective | 4 | 7 | 2 |
| Clean | 4 | 7 | 0 |

Defective mode contains a seeded HTTP 404 and JavaScript initialization error. Each confirmed finding requires two matching clean-context replays. These are fixture results, not proof of total application coverage or arbitrary business-rule detection.

## Current capabilities

| Capability | Status |
| --- | --- |
| Bounded autonomous HTTP exploration and scope enforcement | Validated |
| Technical defect detection and two clean-context reproductions | Validated |
| JSON reports, local PNG evidence and SHA-256 integrity | Validated |
| Isolated Chromium worker, cancellation and deadline cleanup | Validated for reference fixture |
| PostgreSQL persistence, token-authenticated REST API | Validated |
| Durable job queue, exclusive claims, cancellation and lease recovery | Validated |
| React dashboard, start/cancel, saved results and persisted event replay | Validated |
| PostgreSQL PNG storage and previews | Validated (maintainer-reported) |
| Interactive directed state graph and node selection | Validated (maintainer-reported) |
| Individual Playwright TypeScript regression export | Validated (maintainer-reported) |
| Focused replay of a confirmed finding | Validated (98-check gate) |
| Persisted browser activity, incremental dashboard feed | Validated (maintainer-reported) |
| Configurable bounded execution limits | Validated (143-check gate) |
| Persistent fixture projects and filtered history | Validated (159-check gate) |
| Deterministic form generation and HTTP contract oracle | Validated (179-check gate) |
| Form-specific Playwright regression export | Validated (179-check gate, full log) |
| Focused form replay | Validated (197-check gate) |
| Form-specific PNG evidence | Validated (202-check gate) |
| Live browser cancellation | Validated (226-check gate; maintainer-reported) |
| Interrupted-dispatcher recovery | Validated (241-check local gate) |
| Professional product UI/UX redesign | Light layout and pipeline reviewed positively; integral acceptance pending |
| Authorized external targets, scheduled regression, integrations | Planned |

## Implemented architecture

```mermaid
flowchart TB
    U["Local operator"] --> UI["React + TypeScript dashboard"]
    UI -->|"Bearer token / REST polling"| API["FastAPI · loopback port 18080"]
    API --> DB[("PostgreSQL · jobs, reports, events, PNG evidence")]
    HOST["Trusted foreground PowerShell dispatcher"] -->|"Claim / finish via CLI; poll state"| API
    HOST -->|"Launch / inspect / remove"| W["Dedicated Chromium container · network none"]
    W --> FIX["Fixed synthetic HTTP fixture"]
    W -->|"Structured activity via stdout; copy report after exit"| HOST
    HOST -->|"Lease-checked activity, report and evidence ingestion"| DB
```

The browser worker has no access to the control-plane/database network or Docker socket. The trusted host dispatcher owns Docker operations. PostgreSQL is the authoritative job store; the API serves the compiled dashboard from the same origin. The latest evidence ingestion occurs after report completion, so a report can be available before its PNGs.

The [architecture design](docs/ARCHITECTURE.md) also describes future components. Redis/Celery and WebSockets are not implemented; REST polling and a foreground dispatcher are the current local approach.

| Layer | Current technology |
| --- | --- |
| Dashboard | React, TypeScript, Vite |
| Control plane | Python, FastAPI |
| Browser | Playwright, Chromium |
| Persistence | PostgreSQL, JSONB, versioned SQL migrations; BYTEA screenshots |
| Job lifecycle | PostgreSQL transactions, exclusive claims, leases |
| Progress | REST polling with persisted event cursor |
| Deployment | Docker Compose, dedicated network-none workers |
| Validation | Local pytest, Playwright and PowerShell integration script |

## Local validation

Validation uses loopback port 18081 by default, independently of the local dashboard on 18080. It builds a separately tagged disposable worker image. From Git Bash:

```bash
git pull
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1
```

If 18081 is occupied, append `-Port 18082` (or another free port) to the PowerShell invocation. Avoid simultaneous heavy jobs if the host is resource constrained.

The script builds images, runs the regression/acceptance suites, creates a disposable Compose project, and checks real fixture execution, persistence, authentication, job lifecycle, evidence integrity, UI behavior, active-browser cancellation and forced dispatcher-loss recovery. It removes only its own test containers and volume; local exported reports remain under `artifacts/`.

On restart after dispatcher loss, the trusted host dispatcher reconciles expired fixture leases before claiming new work. It removes and verifies only the exact orphan container associated with each expired job, records cleanup idempotently and continues the queue. Interrupted jobs remain failed with a recovered failure code and are never automatically retried because their side effects may be unknown.

Latest reported full local M1 gate: **273 checks passed** (2026-12-05; exact SHA/full detailed log not supplied). The subsequent focused Dashboard gate passed **5 checks and 1 Chromium test in 41.96 seconds**. The seven operational sidebar destinations use real persisted data; independent exploration pages remain run-level workspaces, not consolidated project intelligence. New validation evidence instrumentation awaits local execution. See [M1 validation](docs/M1_VALIDATION.md), [progress evidence](docs/PROGRESS.md) and the [M1 acceptance audit](docs/M1_ACCEPTANCE_AUDIT.md) for remaining technical/product gaps. No release candidate yet.

The standalone M0 gate is also available:

```bash
docker build -f infra/Dockerfile.m0 -t qaforge-m0 .
docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m qaforge-m0
```

Expected suites: 28 regression, 4 HTTP acceptance, 6 isolation/cleanup. Do not remove isolation or disable Chromium sandbox to pass tests. Feature development uses maintainer-run local validation, not GitHub Actions.

## Roadmap

| Milestone | Deliverable | Status |
| --- | --- | --- |
| M0 | Autonomous CLI run against controlled demo | Functional gate passed; reviewed |
| M1 | Local dashboard, durable results, generation and replay/export | In progress |
| M2 | Authorized staging targets and regression engine | Planned |
| M3 | Scheduled QA, accessibility, visual testing and integrations | Planned |
| M4 | Scaling, hardening and production readiness | Planned |

QAForge does not infer arbitrary business rules from DOM alone. Explicit contracts and reproducible technical oracles define confirmed findings. The current single-operator fixture prototype is not a production security boundary for external targets.

## Documentation

- [Development progress and evidence](docs/PROGRESS.md)
- [M1 validation and operation](docs/M1_VALIDATION.md)
- [M0 validation](docs/M0_VALIDATION.md)
- [Requirements](docs/REQUIREMENTS.md)
- [Architecture design](docs/ARCHITECTURE.md)
- [Implementation roadmap](docs/IMPLEMENTATION_PLAN.md)
- [Validation and acceptance plan](docs/VALIDATION_PLAN.md)
- [Security and safe autonomy](docs/SECURITY.md)
- [Agent development instructions](AGENTS.md)

## License

[MIT](LICENSE).

### Form-enabled fixture projects

When creating a new project, select **Navigation + synthetic form tests**. This explicitly authorizes only the fixed stateless POST `/form-submit` with generated synthetic payloads. Existing and default projects remain GET-only. The runner inspects the approved form fields, generates six cases, compares actual HTTP responses with a versioned contract and reproduces unexpected results twice in fresh contexts. Defective mode is expected to show three confirmed defects (two navigation and one form contract violation); Clean mode should show zero. Expected HTTP 400 and 409 validation responses are not defects. Confirmed form findings retain HTTP observations and two matching reproductions. They expose **Export form Playwright test** (validated) and **Replay form finding** (validated). Focused form jobs submit only the selected case twice, not the full suite. New full form runs can also capture a verified PNG on the second matching reproduction (acceptance pending). Historical form reports remain readable without images. Focused replay jobs do not create new PNGs. No arbitrary target or write method is enabled.

First product UI iteration: light neutral canvas, restrained blue accents, semantic status colors, persistent project context, sidebar navigation, Overview, Projects, Test runs and dedicated New run views. Run investigation separates Activity, Findings & tests, State explorer and Replay result. Job history supports search and status filtering. Form finding actions/evidence are outside the case table. Existing API, auth, budgets, replay/export, and persistence contracts unchanged. No mock data or added dependencies. The redesigned dashboard has not yet been visually approved or executed locally. The script gate remains 202 checks; the browser acceptance cases now navigate the new views and check page overflow at 1440, 1024 and 390 CSS pixels.

Second product UI iteration — execution workspace. Maintainer accepted the general light color direction and organization in local screenshots, but requested replacing the flat Event timeline and Robot activity lists with interactive pipeline nodes. Run progress now displays actual persisted lifecycle records, an unrecorded outcome placeholder while nonterminal, selected record reason/timestamp and expandable technical records. Execution flow groups consecutive observed browser events at operation starts (navigation, replay attempt, form submission, terminal worker event), renders connected selectable cards and exposes exact chronological output, HTTP observations, action counters and receipt times. Follow latest tracks incoming batches; previous/next and first-signal navigation permit inspection without automatic selection changes. Raw activity stream remains available with a signal filter. Completed runs can open recorded findings/replay results from relevant nodes. No fabricated progress percentages, timings, evidence links or inferred causal graph. The selected node describes observed chronological records, not an exact real-time browser position; no backend changes or new dependencies.
Expected local gate: 202 script checks and 55 pytest cases (existing UI acceptance expanded). No runtime validation by agent.

Same-route semantic discovery slice: a fixed catalog dialog is now opened by a real, explicitly authorized button click. The worker verifies a unique approved DOM control and closed-to-open dialog state, retains the same URL with a distinct versioned semantic identity, and records a typed open_dialog edge. The browser guard blocks requests during the semantic operation; no new network permission or POST is introduced. One extra action and state count against the existing budgets. New full fixture runs expect five states and eight transitions (four URL states/seven navigation edges plus one dialog state/edge); prior reports remain readable/importable with their original four/seven graph. Focused replay paths do not execute dialog discovery. Full job commits require the new semantic version. The State explorer shows the extra node/edge and source document status; Execution flow shows Opening dialog / Dialog opened (same URL) without inventing a network response. Existing light design is retained.
Expected local gate: 205 script checks and 58 pytest cases. Local execution pending. The future Reports module is planned, not operational: professional executive/execution/defect/coverage/regression views and proposed PDF/HTML/Excel/JUnit exports, in addition to the current JSON and Playwright capabilities.

## Navigation frontier increment

Navigation frontier increment: record the active/pending authorized navigation paths and any pending approved catalog dialog action, with observed state and verified transition counts. Full runs include a completed navigation frontier in the persisted graph response. Migration 009 stores a bounded validated summary on budget-exhausted full jobs when the worker returns one, without creating a successful fixture_runs record. The summary is committed atomically with the terminal job status. If the supervisor terminates before a worker report is available, the frontier is unknown; no guessed pending tasks. Focused replay is excluded. Historical graphs remain readable. The UI shows the recorded frontier in State explorer and partial Activity results. This is navigation work only, not a resumable checkpoint, pending form cases, defect replay work or a coverage percentage.

Expected 213 script checks (205 + 8) and the existing 58 pytest cases, with expanded semantic and form-dashboard acceptance. Added checks cover empty completed frontiers, persisted partial summaries for action/state/request limits and survival after recreation; existing UI test inspects the actual max-states=1 job. Maintainer reported the previous semantic discovery suite passed; detailed counts and checkout not provided. New frontier gate not executed by agent. No dependencies, GitHub Actions, merge or external targets.

## Fixture observation minimization (acceptance pending)

Observation minimization increment: versioned fixture-observation-v1 accepts only the known headings, exact scoped links (including the fixed denial trap) and known static JavaScript oracle. Unknown links are omitted with a generic denial; unknown headings/errors fail closed without persisting raw values. Exception messages become fixed diagnostic categories. Actual PNG capture is permitted only for an independently specified static evidence document; unexpected markup causes explicit omission, not a fabricated/redacted image. Form response screenshots follow the same policy. Completed worker envelopes are validated against a bounded field vocabulary before job commit or trusted import; legacy report imports retain their digest but must satisfy the vocabulary. Existing persisted reports are not rewritten. API validation responses no longer echo submitted values. No new dependencies, network permissions or database migration.

Maintainer reported the prior 213-check frontier gate passed; detailed log/checkout not provided. Expected new gate: 215 script checks and 63 pytest cases (four isolated observation controls and one additional dashboard/API case). Browser tests verify visible synthetic canaries, omitted unsafe navigation/form images, preserved legitimate defect and export output, unknown heading/error/exception fail-closed behavior, captured Python output and schema rejection; script checks reject a modified report before persistence. API tests assert 422 bodies do not echo canary values. Local execution pending. This is a fixed-fixture output policy, not general PII detection or proof of arbitrary active-page screenshot safety, driver/subprocess log sanitization, historical-data remediation or protection of arbitrary operator-supplied project names. Further M2 privacy/security gates remain required.

## Live browser cancellation (acceptance pending)

Live cancellation acceptance: a separate Docker build target live-cancel-tests installs a test-only sitecustomize hook that pauses the actual worker for 20 seconds after its first verified synthetic form response, with a live Chromium context. The production runtime target does not activate this hook. The disposable acceptance project queues a real form-enabled job and a successor, launches the existing dispatcher in a temporary PowerShell job, requires a persisted form_submitted event and a live Chromium process from Docker top, then requests cancellation via the real API. Host monotonic timing starts before the cancellation POST and ends only after Docker confirms the exact container is absent and the API confirms cancelled. The gate requires less than five seconds, the durable queued/running/cancelling/cancelled timeline, no successful report, and successful successor execution using the unmodified worker with six passing form cases. A local live-cancellation.json records the measured outcome. The dashboard explicitly distinguishes stop requested from confirmed cancellation; expanded browser acceptance inspects the actual cancelled execution and its retained form activity. The existing production dispatcher cancellation mechanism is unchanged.

Maintainer reported 'M1 acceptance: 215 checks passed.' for observation minimization; detailed log, timings and checkout not supplied. New expected gate: 226 script checks (215 + 11), with the existing 63 pytest cases and expanded dashboard assertions. No local execution by agent. This measures a controlled active browser after a real form response, not every possible cancellation race or a guarantee of zero actions between a cancel request and the next dispatcher poll. The live cancellation request is API-driven; existing browser tests exercise the Cancel job button separately. Forced dispatcher loss, shutdown EPIPE diagnostics, broader threat/resource tests and engineering gates remain open. No new runtime dependency, network permission, migration, GitHub Actions, merge or release.

## Local dispatcher exclusion — independent review

Independent review of Copilot commit 834666421a914ac9b9f571a11fcd5877c4b81cd5 identified a stale-start race: a live suspended host dispatcher could resume Docker run after another dispatcher had reconciled an expired lease. M1 now uses a Windows named mutex scoped to the local Compose project, shared across processes/checkouts on the same host, held across reconciliation, claim, container creation/start, cleanup and completion. A busy dispatcher returns without touching the queue; an abandoned mutex permits reconciliation after owner death. Browser creation is inert (docker create), and a transaction checks the original lease token and running/cancelling state before a separate docker start using the full immutable container ID. Cleanup operates on immutable IDs and verifies absence before acknowledging completion. The previous trusted manual recover command remains an operator-only control, not a way to bypass the host mutex while a dispatcher may still resume. A delayed create after host death can leave a stopped container requiring cleanup; it cannot start a browser without the separate authorized startup step. This is a cooperative single-host Windows dispatcher design, not multi-host fencing, not protection against an administrator invoking Docker or legacy dispatchers, and not a guarantee of zero actions after a cancel request. Stop all old dispatchers before upgrading. No network permissions, runtime dependencies, migration or frontend changes.

Copilot reported 241 script checks passed; its exact full console output has not been supplied. Static inspection confirms all four observation-policy pytest cases remain in Test-M1.ps1, notwithstanding their omission from the summary. Ten additional checks cover wrong/expired/current lease and cancel authorization, a competing real PowerShell dispatcher during a simulated paused pre-create claim, independent absence of both containers, real active-browser exclusion, attempted restart of the removed immutable ID, and unchanged job/event history on repeated recovery. Expected 251 script checks; 63 pytest cases expected unchanged. Local Windows/Docker execution pending; agent inspected source and test changes but has not executed the gate. EPIPE diagnosis remains next after acceptance. No GitHub Actions, merge or release.

## Shared deadline and cooperative browser teardown

Deadline/teardown increment: supervisor and worker now share an absolute monotonic deadline including Python/Playwright startup. The fixed worker checks that deadline before browser launch and bounds launch timeout by remaining time; a final check prevents success after the deadline. On timeout or cancellation the supervisor notifies the fixed worker through a private stop marker and reserves 350 ms of the existing 500 ms process-group cleanup grace for cooperative Playwright teardown. If the worker does not exit, SIGTERM and SIGKILL remain mandatory fallbacks within the original grace/reap bounds. Supervisor status is not converted into success when a cooperative worker exits zero. No exploration budget extension, changed report schema, new dependency or UI change.

Maintainer reported 'M1 acceptance: 251 checks passed' with retained disposable project artifacts qaforge-m1-test-a751f775; exact detailed log and measured timings not supplied. This confirms the previous dispatcher exclusion gate as maintainer-reported. New gate still expects 251 script checks, and 69 pytest cases (32 regression, 7 HTTP, 8 isolation, 4 observation, 8 dashboard/API, 4 export, 5 form policy, 1 form dashboard). Four added supervisor cases exercise cooperative deadline/cancel, unresponsive fallback, and an already expired absolute deadline. Two added isolation cases exercise real cooperative Playwright pipe closure without EPIPE and one-second full fixture deadline with explicit EPIPE observation and worker report availability. The latter requires incomplete outcome and no surviving browser/driver, but does not hide or silently tolerate an EPIPE as resolved: pytest -rP exposes the captured diagnostics. The suspected cause is concurrent process-group teardown and pipe closure; no root-cause reproduction or definitive fix is claimed. Docker is unavailable to the agent, and direct checkout failed DNS; actual isolated acceptance remains pending. Forced termination can still produce diagnostics. No GitHub Actions, merge or release.

## Explicit verified local artifact retention

Maintainer reported `M1 acceptance: 254 checks passed.` for larger cyclic graph gate, disposable project qaforge-m1-test-942a61e1. Expected 96 pytest cases; individual timing log not supplied. Last full measured log remains qaforge-m1-test-3c159803.

Conservative local retention: new read-only trusted `qaforge.m1_retention` CLI verifies the original canonical report digest and persisted report, completed full dispatcher job (not focused replay or standalone imported report), age from database job updated_at (default 30 days), and every referenced PNG's persisted length, signature and SHA-256. Missing/incomplete/corrupt database evidence is not eligible. Database errors exit 3, rejected proof input exits 2, legitimate ineligible copies return structured reason. `scripts/Remove-M1LocalArtifacts.ps1` accepts explicit project, artifact root and single UUID; dry-run default, `-Apply` required for deletion. Shares the Windows project dispatcher mutex, independently checks exact container absence, rejects reparse points along paths and unexpected entries, validates local manifest/length/hash, then deletes only verified files and empty directories nonrecursively. No database changes, no automatic deletion, no modification to historical reports, no pruning of sole copies, failed/cancelled/active jobs, focused replay folders, arbitrary folders or disposable test reports whose database was removed. Trusted local operator/filesystem and cooperative same-host processes remain prerequisites; not protection against concurrent malicious host writers or administrators, not crash-atomic multi-file deletion. Database backup/restore, database retention and orphan/failed artifact quotas remain open, so this is not a hard aggregate disk bound. The database is the verified persisted copy, not a separate disaster-recovery backup.

Ten new PowerShell acceptance checks operate only on a separate duplicate of the real defective form run in the unique disposable test project. Deliberately age its DB job timestamp by 31 days and temporarily remove one test-only evidence row, then restore from original artifacts; exercise recent, missing stored evidence, dry run, unexpected file, local PNG corruption, report mismatch, explicit pruning, unchanged report/job, verified remaining PNG bundle and idempotence. Original retained acceptance report folder is not removed. Expected 264 script checks and 96 pytest cases. New gate not executed by agent; Windows/PowerShell/Docker validation pending. No new dependencies, migrations, UI or API endpoints; no GitHub Actions, merge or release. Next: reproducible dependency/build gates and explicit architecture/product acceptance.

To inspect a particular local completed run copy, in a repository-root PowerShell session with the existing local Compose environment configured (same QAFORGE_DB_PASSWORD, QAFORGE_API_TOKEN and QAFORGE_API_PORT as Start-M1), with the API/database available:

```powershell
.\scripts\Remove-M1LocalArtifacts.ps1 -Project qaforge-m1-local -ArtifactRoot .\artifacts\m1-local -RunId '<completed-job-UUID>'
```

Only after inspecting the eligible result, explicitly add `-Apply` if you want to delete that verified local duplicate. A busy dispatcher returns a retained result; retry only when idle. Do not remove the only copy of any artifact or treat PostgreSQL as a disaster-recovery backup. No automatic cleanup is performed.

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

Operator procedure: [M1_BACKUP.md](docs/M1_BACKUP.md).

## Focused acceptance workflow — operator feedback

Owner confirmed standalone fingerprint preflight passed at 35b6817 under Windows PowerShell 5.1.26100.10068. Full backup acceptance result not supplied. Owner requested reducing repeated full-suite duration. Extracted the existing eight backup assertions into shared BackupAcceptance.ps1; Test-M1.ps1 still invokes all of them against the broad full fixture history and retains the expected 273 checks / 96 pytest cases. New Test-M1Focused.ps1 supports Fingerprint (host only), Regression, Navigation, Isolation, Observation, Cyclic, Resources, FormPolicy, Exports (existing exact pytest suites in restricted disposable containers), and Backup (one actual completed defective form-enabled job with all three stored evidence PNGs, then the same eight backup assertions; 11 script checks including setup and fingerprint). Backup uses a unique disposable Compose project and separate default port 18082, does not touch the persistent workspace. Focused pytest output is retained as focused-pytest.log; resource measurements are visible there rather than copied as standalone JSON. Focused result is explicitly NOT full acceptance; elapsed wall time includes setup and cleanup. The focused backup does not recreate the full suite's diverse historical replay/cancellation data. UI/dispatcher/retention integration remains in the full gate for now. Use targeted tests after small component changes, run full acceptance before milestone closure and after cross-component changes. No runtime, API, schema, dependency or frontend changes. Existing in-flight owner validation can finish without these changes; no need to restart it. New runner unexecuted by agent, Windows/Docker validation pending. No GitHub Actions, merge or release.

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite Backup
```


Current closure status: [M1 closure review](docs/M1_CLOSURE_REVIEW.md). Do not treat historical increment headings below/above as the latest status; the closure review and progress log distinguish implementation from executed evidence. M1 remains open; no external targets or release.


## Current M2 slice

Select a project and a concrete environment to start a bounded synthetic run. Projects manages additional immutable fixture environments; All environments aggregates browsing only. Independent Findings and State explorer consolidate the latest 50 scoped completed reports, with source-run evidence links and explicit historical semantics. Test runs retains the execution-specific details and replay/export; Reports downloads exact stored JSON. Additional environments are logical synthetic test configurations, not real deployments. Development branch acceptance remains pending; do not downgrade a schema-10 persistent volume to schema-9 M1 code.


Offline dependency inventory is also available on this branch: `scripts/dependency_inventory.py` checks adopted lock integrity and records pins and declared licenses. Four synthetic unit controls passed. It is not a vulnerability scan or license approval; see progress and validation documentation.


### Latest M2 development increment
Offline external read-scope preflight (51 unit cases passed) and a bounded controlled UI anomaly probe (16 unit cases passed plus real static Chromium control without sandbox) are available. Four UI candidate categories: broken image, horizontal overflow, clipped text, obstructed control. Neither module enables external target execution; UI probe is not yet part of persisted runs or Findings. Focused TargetPolicy and UIProbe suites and the expanded full gate are prepared for the reference Windows/Docker host. M1 general Overview/sidebar visual direction accepted; M1 and M2 release gates remain open. See [progress](docs/PROGRESS.md).


Latest reported M1 full local rerun: **273 checks passed** (2026-12-05, after the visual review). See closure review for evidence limitations and remaining gates. M2 disposable acceptance is next.


## Maintainer focused M2 TargetPolicy and UIProbe acceptance — 2026-12-05

Owner supplied Windows/Docker Desktop logs on feature/m2-environments after git pull (already up to date; exact tested SHA not printed). TargetPolicy: 51 pytest passed in 0.05s, focused script 1 check passed in 4.94s, artifacts qaforge-m1-focus-b76733b7. UIProbe: 17 pytest passed in 1.61s, focused script 1 check passed in 5.92s, artifacts qaforge-m1-focus-4b9160cf. Both used the restricted network-none worker command, and UI probe includes Chromium with sandbox enabled in the controlled static test. Cached dependency layers; not cold builds. Owner-reported focused fixture evidence establishes offline policy controls and synthetic UI probe acceptance on the reference host, not actual external authorization/egress, integrated UI findings, full M2 acceptance or release. validation-evidence.json not supplied. Next: disposable Environments (migration, scoped history, live fixture jobs and project intelligence), Backup and Dashboard gates. Do not start the persistent workspace on schema 10 until migration/backup gates and verified pre-upgrade backup. No runtime changes in this checkpoint.


## Maintainer focused Environments acceptance — 2026-12-05

Owner supplied full reference-host Windows/Docker Desktop log after fast-forward 05fc03a..8842d15 on feature/m2-environments. Focused Environments: 16 script checks passed in 69.44s; real Chromium test 1 passed in 2.32s. Artifact folder qaforge-m1-focus-1da52eae. Worker dependency build cached; frontend npm ci and TypeScript/Vite production build succeeded. PowerShell 5.1.26100.10068 fingerprint parser passed for schemas 9 and 10. Default form-enabled job 33b8ef2a-f4cb-4331-9de3-77f30ab7306e and narrower navigation-only job ef21c114-91cd-4bf4-854a-dad6673a4c01 completed and evidence verified/stored. Immutable/idempotent environment creation, scope widening rejection, cross-project filtering/enqueue and cross-environment replay rejection, independent budgets/history, real clean replay d6b4ad15-4414-41f5-91f0-c9f5b365f257 inherited source environment and returned not_observed. Recreated services retained report digest and environment association. Schema 9->10 genuine-history migration in separate temporary database passed, preserving jobs/reports/events/activity/evidence and rejecting cross-project FK. Real environment dashboard management, filtered history and consolidated insights control passed. Disposable Compose containers, networks and volume removed. This is I-level owner-reported focused fixture acceptance, not full M2 or external-target approval; validation-evidence.json not supplied. Next: focused Backup and Dashboard; then full development-branch regression. Persistent workspace upgrade remains blocked pending verified pre-upgrade backup and disposable gates. No runtime changes in this checkpoint.


## Maintainer focused Backup and Dashboard acceptance — 2026-12-05

Owner supplied reference-host Windows/Docker Desktop logs after fast-forward 8842d15..f3f7c6f on feature/m2-environments. Backup: 11 script checks passed in 41.44s; artifacts qaforge-m1-focus-b4cce5ad. Real completed form-enabled defective run 3ef81609-9af3-4291-8e7a-b059dbebc868 with stored evidence. Backup refused running API, verified archive SHA-256, included all eight schema-10 tables, restored transactionally into fresh isolated PostgreSQL with exact matching row fingerprints including report JSON and PNG bytes, rejected corrupt archive before restoration, left source unchanged, restarted original API with report/job intact. Disposable resources removed. Dashboard: 5 script checks passed in 40.65s; Chromium 1 passed in 2.85s; artifacts qaforge-m1-focus-faec1ba9. Real defective and clean form jobs 2f349f97-606b-4543-9fa1-6541f35ed6ac and 89e5ac19-edb0-4f94-a597-0e4b3e1a8b69 completed and evidence verified/stored; sidebar workspace control passed; disposable resources removed. Both passed v9/v10 fingerprint parser on PowerShell 5.1.26100.10068. Cached builds, not cold builds. All five focused M2 development suites now passed, plus prior full M1 rerun. These are owner-reported I-level fixture controls, not full M2 acceptance or external target permission. Actual validation-evidence.json and backup manifest/verification files were not supplied. Next: full development-branch regression (expected 287 script checks / 171 pytest cases), then verified pre-upgrade backup of quiescent persistent M1 workspace before starting schema 10. Separate historical v9 archive restore on M2 and persistent upgrade remain unverified. No runtime changes, merge, release or change in external-target policy.


## Maintainer full M2 development-branch regression — 2026-12-05

Owner supplied complete Windows/Docker Desktop log after fast-forward f3f7c6f..f22d997. `M2 environment regression (includes M1): 287 checks passed.` Artifacts qaforge-m1-test-fc76205b. Observed pytest counts: 108+13+14+1+4+1+5+8+9+5+2+1 = 171 passed; no pytest failures reported. Cached builds, not a cold build. One-second cooperative deadline EPIPE=False, worker report available. Controlled cyclic fixture 13 states/28 transitions (84/83 actions/requests clean, 92/91 defective). Three-run resource profile: peak cgroup memory 216399872 bytes, 2 GiB limit, failcnt delta zero, 51130 artifact bytes; not general scaling evidence. Real live Chromium cancellation and container removal acknowledged in 1.585s; dispatcher-loss recovery passed, orphan removed, interrupted job quarantined. Form, replay, generated exports, project/environment policy, consolidated UI, v9->10 genuine-history migration, retention and schema-10 eight-table backup/restore passed. Expected negative controls rejected. Two final cleanup diagnostics report already absent environment-job containers; disposable Compose services, volume and networks removed. Cleanup diagnostic noise remains to improve separately; no rerun of suite requested solely for this. This is I-level reference-host fixture regression for current M2 slices, not full M2 roadmap completion, external authorization or independent release evidence. validation-evidence.json was not provided. Next: quiesce persistent local workspace, create and verify schema-9 backup with compatible existing PostgreSQL image using schema-aware M2 scripts, preserve local config/host artifacts privately, and review result before starting M2 on that volume. No merge/tag/release or external execution authorized. M1 remaining technical and formal decisions unchanged.


## Maintainer persistent pre-upgrade backup verified — 2026-12-05

Owner supplied verification JSON from the existing local M1 workspace backup workflow using schema-aware M2 scripts. Schema qaforge-m1-backup-verification-v1, versions 1..9, verified=true, container_removed=true. Archive SHA-256 d2a6763b82ca90e01cec15cd767d8edca0c90b40deae9ced9f2da5adca75f07e. Restored row counts: fixture_projects 1, fixture_jobs 11, fixture_runs 11, fixture_evidence 14, fixture_job_events 33, fixture_job_activity 472, qaforge_migrations 9. All seven restored table fingerprints reported matching. This verifies schema-9 archive restoration using the M2-compatible verifier and supplies a pre-upgrade recovery point; backup folder and raw archive remain with owner, not committed. Keep archive, manifest, verification, original host artifacts and local credentials privately. Owner can now start M2 on quiescent local workspace and inspect schema 10 plus preserved history; actual persistent migration and visual review remain pending. Do not start schema-9 code on schema-10 volume. No external target permission, merge, tag or release. No runtime changes.


## Maintainer local M2 startup confirmation — 2026-12-05

After the verified schema-9 pre-upgrade backup and instructions to start the M2 branch against the existing local workspace, the maintainer confirmed that it works. Owner-reported startup success; no screenshot, post-upgrade schema query, row fingerprints or independent confirmation of every historical record was supplied. The pre-upgrade backup remains the recovery point. Do not start M1 schema-9 code against the upgraded volume. Current M2 environment and recent-insights increments have passed disposable focused and full regression; external execution, integrated UI findings, authentication, saved suites/builds and regression engine remain pending. No merge, release or change in authorization policy.


### Current M2.3 development
Implemented inactive expiring read approvals, serialized request admission and a pinned HTTPS read transport (65 new offline unit controls passed). External execution remains disabled; these components are not wired into the browser/dispatcher or API. No migration or runtime changes; current local workspace need not restart. Focused TargetPolicy now expects 116 pytest cases. See progress and security for limitations and remaining gates.


Latest M2.3 increment: six real loopback TLS/HTTP tests and thirteen child deadline tests passed locally (84 cumulative new component cases). TargetPolicy now expects 135 cases. External runs still disabled; no schema or running product change. See PROGRESS.md for exact evidence and limitations.


### M2.3 target configuration (development branch)
feature/m2-target-config adds schema-11 persistent HTTPS target drafts, explicit read-policy approval/revocation, and Projects UI; external execution remains disabled. 23 new pure controls passed (107 cumulative local component tests). Actual new frontend/DB/API/Chromium, migration and backup gates pending. Stable feature/m2-environments remains schema 10. Do not upgrade persistent workspace until disposable gates and fresh verified backup. See PROGRESS.md.


## M2.3 consolidated target readiness gate — 2026-12-05

Owner requested continued implementation and to be informed only when their action is needed. Reviewed the schema-11 implementation and existing disposable acceptance. Commit 5d25d4b adds focused TargetReadiness: one build and disposable Compose project run TargetPolicy, fingerprint parser, genuine fixture job, Environments (including v9->10->11 historical migration and separate existing v10 nondefault environment), target configuration API/Chromium, and nine-table Backup/restore. Expected 26 script checks, 160 pytest cases (158 policy/model + 1 environment Chromium + 1 target Chromium). This is not full M2 acceptance or an external networking gate. UI now defaults/clamps proposed request limit to selected environment cap, with control for switching environments; explicit SQL timestamp type for approval expiry. Local Python 3.13.5 rerun in /tmp/qaforge-m23: python -m pytest -q -p no:cacheprovider -> 107 passed in 4.95s; configuration model/test git hashes 0b9c827d90005186452275c447aad775ae3a93e4 and 5213a4add1858f49b7848338990059e2c93aa060 match committed files. No local Docker, PostgreSQL, PowerShell or new frontend execution. Real schema-11 validation is the current blocking operator step. Use a detached separate Git worktree at origin/feature/m2-target-config and alternate port 18083, preserving the running schema-10 checkout/dispatcher, credentials, data volume and current branch; do not start Start-M1.ps1 in the validation worktree. Run Test-M1Focused.ps1 -Suite TargetReadiness -Port 18083. No external gateway execution, no persistent upgrade, no merge/tag/release. Next after acceptance: separately enforced gateway/worker network boundary and durable approval-to-run binding.


## M2.3 owner UX feedback — 2026-12-05

Owner screenshot of schema-10 Projects showed all create forms permanently visible and asked to nest Environments under Projects in sidebar, open creation on demand, and locate each environment URL. Commit d9c17e6 on schema-11 feature/m2-target-config separates Projects (project list, current project policy, Manage environments, + New project) and Environments (indented permanent child navigation item, scoped list, selected environment, + New environment, external target records). Creation forms show only on explicit action, with Cancel and hide on successful save, independent project creation vs run budget, existing idempotency guards retained. Target UI uses + Configure URL and Base URL (HTTPS origin), scoped to concrete environment, no default real URL, preserves separate explicit approval and disabled execution. Follow-up moves open forms to top of grid and labels current fixture origin distinctly; new environments configure target URLs after creation (not one atomic create request). Multiple immutable target proposals may exist per environment; no runtime-active external URL yet. Updated dashboard, environment, target and workspace Chromium acceptance for new navigation, hidden forms, cancellation, scope changes and eight menu destinations; TargetReadiness already exercises environment and target controls including project form visibility/cancel. No schema/API/runtime changes in this UX checkpoint; no actual frontend build or browser tests executed by agent. TargetReadiness expected 26 checks / 160 pytest unchanged; run in separate worktree as previously documented, refreshing its detached checkout if created before this change. Full dashboard and full regression still pending. No persistent upgrade or external execution authorized.


## Maintainer TargetReadiness acceptance — 2026-12-05

Owner provided complete Windows/Docker Desktop log for detached validation worktree at 015ad9577aed902f9484f398f7dc2b98b3b48cf1, separate from persistent schema-10 installation. TargetReadiness: 26 checks passed in 86.5s, 158 policy/model pytest passed in 3.56s, environment Chromium 1 passed in 2.20s, target configuration Chromium 1 passed in 2.04s (160 total). Artifact folder qaforge-m1-focus-826a1342. Cached worker dependencies, successful frontend production build. Fingerprint parser supported schemas 9/10/11. Genuine fixture runs, scoped history, replay, service recreation, v9->10->11 historical migration and existing v10 environment preservation passed. Nine-table archive including approved target record verified/restored with matching fingerprints, corruption rejected, source history and target policy survived API restart. Disposable containers, networks and volume removed. This is owner-reported integration evidence for exact revision 015ad95; validation-evidence.json not supplied. Subsequent UX commits d9c17e6 and 0dea40f were NOT included in the tested revision. New sidebar/form behavior remains unvalidated; refresh detached worktree and run focused Targets and Environments, not full TargetReadiness. No persistent schema upgrade until UX checks and fresh verified schema-10 backup. No external runtime approval, merge or release.


## Maintainer focused UX acceptance — 2026-12-05

Owner provided complete Windows/Docker Desktop logs at detached worktree revision 864e7d5c24f7521b3df3852b18559e8e511dde05. Targets: 4 checks passed in 33.27s, Chromium 1 passed in 2.21s, artifacts qaforge-m1-focus-5f3d70c4. Environments: 16 checks passed in 60.45s, Chromium 1 passed in 2.33s, artifacts qaforge-m1-focus-bce5de7d. Frontend production build passed. Updated Environments navigation, hidden creation forms/cancel, target URL configuration and approval, budget scoping and history controls exercised. Schema 9->10->11 migration again passed; disposable containers, networks and volumes removed. Earlier 015ad95 TargetReadiness supplies backend/backup evidence. These focused results are not exhaustive visual review, full regression at current revision or external runtime authorization. Full project-create Dashboard acceptance remains pending. Next: quiesce persistent schema-10 installation and verify a fresh backup using schema-aware scripts before upgrading to 11. No merge, release or persistent migration performed by agent.


Latest M2.3: inactive bounded Unix-socket static document bridge with independently enforced exact scope; 20 local controls passed. GatewayBridge reference Docker gate prepared (2 checks / 22 pytest expected), not yet executed. No external runtime activation or database/UI changes. See PROGRESS.md for evidence and local Chromium blocker.


## Maintainer GatewayBridge partial acceptance and Windows argv fix — 2026-12-05

Owner supplied Windows/Docker Desktop output at f2219598ab2ce9343fafbab2a6bed8bb70743045. The network-none worker completed 21 pytest cases in 2.32s (20 IPC tests and one sandboxed Chromium/separate broker-process control), with the first script check passed. Worker image tag qaforge-focus:qaforge-m1-focus-5e2f803b. The second, separate-container gate never started its broker: Windows PowerShell 5.1 native argument handling removed the embedded double quotes around /ipc in the root socket-volume initialization Python command, causing SyntaxError and Docker exit 1. No assertion failure in the gateway or Chromium cases already executed. No successful validation manifest or complete cleanup evidence supplied. Fix: use the explicit Docker --workdir /ipc on the disposable mounted volume and os.getcwd() in the Python initialization code, eliminating embedded quotes while preserving owner 10001:10001, mode 0700, network none and narrowly scoped CHOWN capability. No production code, policy or acceptance criterion changed. Fix not yet executed on Windows/Docker. Rerun focused GatewayBridge only; expected 2 checks and 22 pytest. Full M2 and actual external transport remain blocked. The log references the main QAForge checkout rather than the separate validation worktree; prefer the existing validation worktree, and do not start an older schema runtime on the persistent volume. No persistent migration/backup confirmed by this result.


## Maintainer GatewayBridge acceptance — 2026-12-05

Owner reported GatewayBridge successful rerun following Windows argv correction fcfc473: 21 pytest passed in 2.34s, separate-container Chromium acceptance 1 passed in 0.68s, broker reported exactly two approved documents, 2 script checks passed in 11.39s. Artifact folder qaforge-m1-focus-0d63c60c in main checkout. Exact checked-out SHA and validation-evidence.json not included in this excerpt; attribute evidence to owner-reported post-fix run, not independently verified revision or cleanup. This establishes controlled separate-container network-none browser/internal fixture broker communication and direct connection denial, not live upstream transport, durable run binding or external target execution. No new persistent migration evidence. Next: integrate stored authorization into durable per-run admission and bounded trusted transport without activating real targets. No release or merge. No repeat GatewayBridge requested solely for this documentation change.


Latest development branch feature/m2-durable-admission: schema-12 trusted admission ledger and committed reservation-to-pinned-transport composition. 60 new unit controls passed; PostgreSQL/migration/backup acceptance pending (TargetReadiness expects 27 checks / 220 pytest). Schema-11 branch unchanged; external runs disabled. See docs/PROGRESS.md.


Latest M2.3: schema-12 owner TargetReadiness passed (27 checks / 220 pytest). New supervised static TLS pipeline and deterministic BFS explorer: 44 local pytest passed; TargetPipeline Docker gate (4 checks / 45 pytest expected) pending. No new schema/UI or external execution activation. See PROGRESS.md.


## Maintainer TargetPipeline partial result and private volume setup fix — 2026-12-05

Owner supplied Windows/Docker Desktop output at 8fb9bffec4465763a88f58e87ad9cd0ef31d7ea6, disposable project qaforge-m1-focus-6ba71d24. Fingerprint parser, fixture project creation and all 44 pytest passed (1.32s); three script checks completed before OpenSSL reported 'Can't open "key.pem" for writing, Permission denied'. Integrated broker/browser gate never started. Compose cleanup of API/DB/network/DB volume observed; no complete success manifest supplied. Cause at the certificate-volume write boundary; exact Docker ownership/copy-up mechanism not established by log. Corrected fixture setup: disable volume copy-up on every mount, remove mount-relative workdir dependence and native inline Python/OpenSSL argument quoting, validate root-owned empty volumes, explicitly assign UID/GID 10001:10001 and mode 0700, verify mode/owner again as explicit unprivileged user before generating ephemeral key/cert using absolute paths and umask 077; verify both files are nonempty mode 0600. Broker explicitly runs as same nonroot identity with certificate volume readonly. Root init retains only CHOWN and no network. No production code, policy, schema or test assertion weakened. Local actual Linux exercise using root initialization, setpriv --reuid=10001 --regid=10001 --clear-groups and OpenSSL: both directories 10001:10001 mode 0700, both files mode 0600 and OpenSSL hostname check for example.com passed. Tested helper blob 4b85fcec84cf2e48c41e6d5ef435366e31715fb5. Local directories, not Docker volumes; Windows/Docker fix remains unverified. Rerun TargetPipeline only; same expected 4 checks / 45 pytest. No persistent workspace change or external execution.


Latest M2.3: controlled TargetPipeline accepted by owner (4 checks / 45 pytest). New reviewed IPv4 resolver and bound static transport, 27 local tests passed; TargetEgress (2 checks / 38 pytest expected) pending. Independent OS-level broker egress and live run lifecycle remain blocked. See docs/PROGRESS.md.


Latest M2.3: owner TargetEgress passed 38 pytest / 2 checks; default-deny dedicated namespace nftables plan and native fixture gate prepared. 17 local rule tests passed; TargetFirewall expected 2 checks / 17 pytest plus actual kernel control. Production connector integration and external runs remain disabled. See docs/PROGRESS.md.


## Maintainer TargetFirewall partial result and fixture startup correction — 2026-12-06

Owner reported at exact revision 9c2ed6942eab081aa61f7872f8528306a8234d5f: firewall-tests image built successfully including nftables; 17 pytest passed in 0.04s and first script check completed. Disposable fixture IPv4 extraction failed with 'Invalid fixture IPv4 destinations', before positive socket baseline, nft installation or kernel counters. Internal startup traceback was not captured by previous script, so exact root cause is not confirmed. Inspection identified missing PYTHONPATH=/app/backend for direct Python fixture invocation (pytest separately adds backend to import path). Local reproduction with an equivalent direct import probe in backend/tests and the existing target_firewall/target_scope modules: without PYTHONPATH, ModuleNotFoundError: No module named 'qaforge'; with PYTHONPATH pointing to backend, import succeeded. Existing local 17 unit tests reran successfully in 0.04s. Corrected both normal fixture and temporary setup container environment, added explicit readiness markers for each listener/holder, bounded startup wait, JSON inspect validation of running state and exclusive named internal network, three distinct IPv4 addresses and startup logs/state retained on failure. No policy change, no extra privilege, no host firewall or persistent workspace mutation. PowerShell/Docker native kernel gate remains unexecuted in agent environment. Rerun TargetFirewall only (expected 2 script checks / 17 pytest plus native control).


Latest M2.3: owner TargetFirewall passed actual kernel control. New private per-session connector IPC and reserved transport composition; 23 local socket tests passed, TargetConnector expected 61 pytest / 1 check. Production provisioning and real external runs disabled. See docs/PROGRESS.md.


Latest M2.3: owner TargetConnector passed 61 pytest. Combined TargetTopology harness prepared (3 checks / 1 Chromium pytest expected plus native process and firewall assertions), not yet executed. No new migration or production external execution. See docs/PROGRESS.md.


Latest M2.3: owner combined TargetTopology passed. Schema-13 controlled observation report persistence and scoped read API implemented, 20 local pure tests passed. TargetReports pending (7 checks / 21 pytest expected). No dashboard live-run activation or persistent migration. See docs/PROGRESS.md.


Latest M2.3: owner TargetReports passed 7 checks / 21 pytest including nonempty schema-13 restore. New Reports workspace static observations view implemented, TargetReportUI (5 checks / 2 Chromium pytest expected) pending. No new migration, persistent change or external activation. See docs/PROGRESS.md.


Latest M2.3: owner TargetReportUI passed 5 focused checks. Trusted launch manifest preparation/check and atomic claim implemented; 27 local tests passed. TargetLaunch expected 4 checks / 27 pytest plus disposable DB control. Production launch/provisioning and actual public target still disabled. No new migration. See docs/PROGRESS.md.


Latest M2.3: owner TargetLaunch passed 4 checks / 27 pytest. Manifest-driven controlled provisioning and reusable browser worker implemented, 6 new local tests passed. TargetProvision expected 6 focused checks / 6 pytest plus actual Chromium/native topology. General production launcher and actual external target still disabled. Schema unchanged; see docs/PROGRESS.md.

Latest M2.3: owner TargetProvision accepted (6 checks / 6 pytest, 44.12s). Trusted host terminal control now makes the controlled broker wait for verified browser exit rather than a fixed request count. 14 local tests passed; new TargetLifecycle gate (7 checks / 38 pytest expected) pending. General connector, whole-run cancellation/recovery and public execution remain disabled. See docs/PROGRESS.md.

Latest M2 batch: previous TargetLifecycle accepted (7 checks / 38 pytest, 46.09s). Controlled cancellation/recovery, shared roles, schema-14 manifest binding, offline contract preview and report comparison implemented. 54 local module tests passed; consolidated native gate pending: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TargetLifecycleBatch -Port 18084` in QAForge-durable-validation. Expected 30 checks / 80 pytest. M2 is not complete; see docs/PROGRESS.md.

Latest M2.5: M2.5 first vertical slice: persistent Test library under TEST AUTOMATION, schema 15. Discover replayable confirmed navigation/form cases in latest 50 scoped reports; explicitly save up to 100 immutable case references per environment. Source report SHA-256 and derived replay plan SHA-256 are verified on save/list/export/replay. Composite database FK enforces exact source scope. Save is idempotent by source identity. Exports reuse existing safe TypeScript exporters, and single-case replays reuse the existing bounded dispatcher/idempotency and environment limits. No script upload, new network permission, suite execution, editing/deleting, baseline or build identity yet. Actual local CPython 3.13.5 execution: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_test_library_model.py -> 16 passed in 0.06s. Both locally reconstructed files matched committed Git blobs 9349e44115a2dd9e9f74735d02b08c9b209632d3 and 84f15563f02dc56d9bb804e7049e0b3f711d11bf. These pure tests use explicit stub planners; native exporter, DB, frontend, actual replay and migration/backup gates remain unexecuted locally. Docker and PowerShell unavailable; repository direct clone unavailable, connector commits used. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TestLibrary -Port 18084`. M2 incomplete.

TestLibrary owner frontend build failed with TS2304; Dashboard library scope key corrected. Re-run the same focused gate; native acceptance pending.

Latest M2.5: M2.5 immutable Test suites: ordered 1–10 saved test IDs per suite, up to 20 suites per environment, explicit clean/defective fixture mode, scoped composite FKs for membership and job identity. A suite launch is a single transaction under the existing queue advisory lock, using the existing validated enqueue implementation and rechecking saved provenance. Queue capacity and any invalid member abort the entire group. Retried create/launch keys preserve exact identities. Group history presents each job and aggregates actual replay evidence as queued/in_progress/terminal with not_observed/reproduced/incomplete outcome. Failed/cancelled/inconclusive members prevent an all-clear. No new external action authority, custom scripts, suite editing/deletion, suite-wide cancel, scheduling or build identity. Local pure tests actually executed in a reconstructed isolated directory: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_suite_model.py -> 23 passed in 0.09s. git hash-object matched committed blobs 10feee703f4b69c957da298e0a38cbade80b9f0f and 478f37f05e6bda9c75058a578d92842bcebead0a. No Docker or PowerShell executable in the local environment; frontend build, PostgreSQL and real dispatcher gate remain pending. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TestSuites -Port 18084`. M2 incomplete.

Latest M2.5: M2.5 Regressions: optional operator-supplied ASCII build_ref on fixture suite runs, one immutable baseline per suite chosen explicitly from fully observed terminal labelled runs, scoped comparison against terminal labelled candidates, including incomplete ones. Comparison requires same ordered test membership, source report/plan hashes and execution budgets, and rechecks saved provenance and actual persisted job plan digest. Newly reproduced, no longer observed, unchanged and incomparable are distinct; failed/cancelled/diverged cases cannot establish absence. Old runs stay unlabelled. Build labels are not attested build identities; results compare synthetic fixture modes only, not real versions or proof of a fix. No baseline replacement, cross-environment comparison, real target execution or new worker authority. Observed in container CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_regression_model.py -> 30 passed in 0.06s. Both locally reconstructed file hashes match Git blobs 74feab4adfab1677662fdcbabb1b28e0c50c5d98 and f51986d9cfc4cf9d408f9ac104a33c5c3cee1e48. Docker, PostgreSQL and PowerShell not available in local environment; complete TypeScript build and native acceptance not executed. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TestRegressions -Port 18084`. M2 incomplete.

TestRegressions owner partial gate: 30 pure tests and four real replays passed; exact accessible suite selector failed. Corrected all three select labels and verified the selector failure/fix in minimal local Chromium/Playwright fixture. Re-run the same native gate; migration/backup and full UI acceptance remain pending.

Latest M2.6: M2.6 API testing first vertical slice: read-only OpenAPI GET status assertions against existing manifest-bound completed controlled static observations. Uses the existing bounded JSON preview, exact scope and canonical report digest/structure check. Distinguishes declared, undeclared and unverified statuses; skipped operations counted without exposing excluded strings. No new target connection, no contract persistence, no arbitrary executable input. A declared 404 is not a healthy response and an unvisited path cannot pass. Response is bound to session, target, policy, manifest, report and exact raw contract SHA-256. This checks observed HTML document statuses (currently 200/404/500), not live JSON API calls or response schemas. UI appears in Test automation; requires a saved observation in a specific environment. Schema stays 17. Actually executed locally: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_status_contract.py -> 19 passed in 0.06s. All six reconstructed files matched committed Git blobs: api_status_contract.py 90fb8a03ec77e5d8bcdb352911d3364c338c6be8, test_api_status_contract.py 61255aca73ec8997a9973e8e3495a8c246deba7d, openapi_preview.py d66d0d000f742f4db1930699134e44140770e97a, target_comparison.py 585257f395dbede5fe30c889bb41de09d70aa6f2, target_report.py 98a5e2d1bac5366119fcf647522a7387348c3e9a, target_scope.py 15d50794381059066db3410b359445e0979d960c. Docker and PowerShell not available in local environment; full TypeScript compilation and native integration remain pending. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiStatusContracts -Port 18084`. M2 incomplete.

Latest M2.6: M2.6 standalone synthetic JSON contract runner: exact fixed logical origin http://qaforge-api.invalid and three fixed GET paths, actual HTTP to an ephemeral IPv4 loopback server without forwarding, caller-selected clean/defective fixtures, bounded 16 KiB raw contract and response, one request per declared path (up to three), no retries. Strict explicit OpenAPI 3.1.0 subset, exact response statuses, application/json, shallow object required fields, boolean/integer/string/null types, scalar const and additionalProperties boolean; unsupported input rejected rather than ignored. Report includes only fixed paths, HTTP status, assertion outcome, mode, exact contract hash and admission counters, never response values. Clean fixture matches three assertions; defective fixture has constant mismatch, scalar type mismatch and undeclared 503. Completion and all_matched are separate; CLI exit 0 means execution complete, not assertions passed. Existing API/web/dispatcher and schema 17 unchanged. No general OpenAPI validator, arbitrary URLs, external DNS/egress, live API route or durable job persistence yet. Observed locally with CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_contract.py -> 25 passed in 0.12s. Actual local HTTP and denied requests, not mocks. Four reconstructed files matched committed Git blobs: api_json_contract.py 91ff39fd2aad0c12afb006dadc8325faa4ddcd2c, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, test_api_json_contract.py 4798bb8aaa8bd5a8c838932877e33580a4dd3dd8. The local process was not run inside Docker network-none; native isolation gate pending. Docker and PowerShell not available locally. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonContracts -Port 18084`. M2 incomplete.

Latest M2.6: M2.6 durable fixed JSON jobs: schema 18 extends fixture_jobs with job_kind (historical browser default), fixed contract digest, minimized API result and result digest. Existing global queue capacity, advisory lock, host mutex, claim/lease, start authorization, cancellation, verified container removal, stale lease recovery and terminal event protocol are shared. API job uses the immutable code-defined fixture-json-v1 preset (three exact synthetic loopback GETs), explicit clean/defective mode, fixed 3 actions/requests, 1 state slot and 5-second supervised deadline; environment defaults must accommodate the fixed budget. Worker runs under existing isolated Docker settings, without browser, external network, DB credentials or raw response persistence. Trusted completion validates exact report schema, source, mode, digest, member order, HTTP statuses, assertion classification, counts and transport audit. Completed means execution finished, not all assertions matched. Invalid completed report fails closed; cancelled or failed jobs have no completed result. New scoped API route queues/lists fixed JSON jobs with shared idempotency keys. API testing launches and lists jobs; Test runs exposes JSON-specific results and lifecycle, not browser activity. No user-supplied contracts or URLs in this durable path, no new network permission or public targets. The existing offline OpenAPI status checker and standalone bounded contract parser remain available. Observed locally in CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_job.py backend/tests/test_api_json_contract.py -> 45 passed in 1.04s (20 new boundary controls plus 25 existing contract controls). All six files matched committed Git blobs; api_json_job.py fd4cf3a2663d4c62f30807cdcf691dd30980e240, test_api_json_job.py 177f3de0fb965a8aa2a1176a90ac76f307542ecb, api_json_contract.py 91ff39fd2aad0c12afb006dadc8325faa4ddcd2c, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, test_api_json_contract.py 4798bb8aaa8bd5a8c838932877e33580a4dd3dd8. The local tests invoke actual loopback HTTP and the completion validator; the supervised CLI, PostgreSQL, PowerShell dispatcher, Docker and full frontend build were not executed here. Reference host validation required. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonJobs -Port 18084`. M2 incomplete.

Latest M2.6: M2.6 reusable synthetic contracts: schema 19 adds fixture_api_contracts and a nullable job foreign key bound to exact project, environment and contract SHA-256. Per-environment immutable catalog capped at 30; unique case-insensitive name and canonical content digest; same exact name/content save idempotent, conflicts refused. The existing bounded OpenAPI 3.1 subset is retained (up to 16 KiB, one to three exact synthetic loopback GETs only), descriptive info/description discarded, required list sorted and optional additionalProperties normalized before canonical hashing. Supported assertion values remain operator supplied; no credentials or real customer data are appropriate. API testing can paste/save/select a contract and enqueue either saved or original built-in preset. Dispatcher obtains the exact bytes from the trusted claim, verifies SHA-256, copies via a temporary host file into the inert isolated container, deletes the host temporary file in finally, and rechecks authorization before start. A hard host loss during staging may leave that non-secret synthetic temp file for operator cleanup. No contract bytes in worker argv or public list/result responses; worker independently checks canonical bytes and digest, runs a private supervised copy, and completion validates operation membership, counts, status classifications and exact stored contract digest. Existing queue, budget ceilings, cancellation, recovery and browser flow unchanged. Synthetic-only; no external URLs or network permissions added, no edits/deletes, no general JSON Schema validation or arbitrary live API testing. Actually executed locally under CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_saved.py -> 13 passed in 3.42s. All seven reconstructed files matched committed Git blob hashes: api_json_saved.py 21e3880fb65a49e9a5e6320881ec9a77e842f0a6, api_json_job.py fe1487beaa1d6e0e7ac8a0dd70b85772b47d2fd5, api_json_contract.py 91ff39fd2aad0c12afb006dadc8325faa4ddcd2c, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, supervisor.py 99d9161d7d45b29e62b14761d8cd0510c5906276, test_api_json_saved.py 1ae8686c9fb1a0fb63cda8d6a1b9caeff6a6242b. Real HTTP, supervised subprocess and altered input rejection executed. Earlier 45 tests not rerun locally against new code; native gate runs all 58 Python tests plus two Chromium cases. No local Docker/PowerShell/PostgreSQL/full frontend build; native acceptance pending. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiSavedContracts -Port 18084`. M2 incomplete.

Latest M2.6: M2.6 bounded scalar assertion extension: existing synthetic OpenAPI 3.1 subset now accepts integer minimum/maximum/exclusiveMinimum/exclusiveMaximum (integer bounds within ±10^12), string minLength/maxLength (0–256 Unicode code points), and homogeneous unique scalar enum of 1–16 members. Boolean is not integer. Rules with unknown keywords, invalid types, contradictory integer/string ranges, unsatisfiable const or enum intersection are rejected; regex, arbitrary expressions, decimals, nested schemas and full JSON Schema remain unsupported. Existing type/required/additionalProperties structural checks precede value checks. New rule violations map to existing value_mismatch classification, and prior contracts/results keep canonical bytes, digest and shape. Enum order is retained in canonical bytes. No change to fixture paths, host dispatcher, UI, DB schema 19 or external authorization. Observed in CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_scalar_rules.py -> 48 passed in 0.62s. All seven reconstructed sources exactly match Git blobs: api_scalar_rules.py e9c947f1b5e7deb23435adbb2148b8ac7d1ec4ab, api_json_contract.py 212957cb751a430893a6183e9fc885f1645ec4e2, api_json_saved.py 21e3880fb65a49e9a5e6320881ec9a77e842f0a6, api_json_job.py fe1487beaa1d6e0e7ac8a0dd70b85772b47d2fd5, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, test_api_scalar_rules.py b8c3a1f795a725df9fafe4cbf53b8fecf836cc7b. Genuine local loopback HTTP and completion validation; previous 58 Python controls not rerun here, Docker/Powershell unavailable. Native focused gate runs all 106 cases under network none; no Compose, DB, migration, backup or browser startup. Reference gate: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiScalarAssertions -Port 18084`. M2 incomplete.
