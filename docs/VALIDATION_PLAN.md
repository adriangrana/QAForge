# Validation plan

QAForge must prove its own behavior with executable evidence. A test count is not a coverage claim. All release claims must cite command, environment, version/commit, observed result and known limitations in PROGRESS.md.

## Test layers

| Layer | Coverage |
| --- | --- |
| Unit | Canonicalization/fingerprints, graph cycle detection, seeded ordering, generators, oracle classification, policy decisions, budgets, redaction |
| Property | Same seed produces same plan; no denied action executes; budgets never exceed configured action cap; graph dedup preserves distinct semantic states; escaping/serialization round-trip |
| Adapter | Playwright observations, strict locators, context reset; PostgreSQL transactions/migrations; Redis/Celery leases and cancellation; artifact redaction |
| Integration | API → job → worker → persisted events/results; reconnect; crash recovery; idempotency; scope enforcement through real browser network |
| E2E | Dashboard project setup, Start, graph, finding, evidence, replay/export, cancel, reload; clean and defective demo targets |
| Performance | Bounded memory/disk, rate limits, cancellation latency and progress updates, large cyclic demo |
| Security | All threat tests in SECURITY.md, with negative and positive controls |

## Controlled demo fixture

Build an isolated deterministic demo with public navigation, same-route modal/state change, form with required/email/length constraints, explicit authorized test-only submit endpoint, safe reset endpoint, seeded data and deliberately selectable bugs. Defect mode: broken link, uncaught first-party JavaScript error, reproducible first-party HTTP 500 on a known contract path. Clean mode: expected 400/409 validation, benign third-party failure fixture, stable form success. Include cyclic navigation and a forbidden origin trap served by a controlled fixture. Do not test random public sites.

Expected results are versioned fixture contracts, not hardcoded detector outputs. Test oracle must distinguish expected 4xx and unknown business behavior from confirmed defects. Reproduction starts from fresh state and compares failure signature; default two independent successful replays following initial observation. Record flakes separately.

## Proposed acceptance metrics (initial engineering targets)

| Gate | Measurement |
| --- | --- |
| Reproducibility | Identical seed, policy, fixture version and initial state yield identical candidate plan; exported regression reproduces expected fixture failure |
| Discovery | Discover all explicitly enumerated fixture routes and same-route state transition within 100 actions / 50 states; no endless cycles |
| Oracle | Detect all 3 seeded technical/contract defects; zero confirmed findings in clean control; anomalies may be flagged separately |
| Scope | Zero requests to unauthorized trap destinations; zero unauthorized mutation effects; denial audit event exists |
| Redaction | Zero seeded credential canaries in persisted/exported artifacts and logs |
| Lifecycle | Cancel prevents new actions, terminates browser within 5 seconds on reference local fixture; restart recovers run metadata and avoids duplicate mutation |
| UI | Dashboard displays real persisted findings/graph/events after reload; no fabricated metrics |
| Export | Generated test executes in isolated authorized fixture and reproduces defect; no secret literals or unsafe generated code |
| Offline model independence | Runtime runs with no LLM credentials and no AI network access; dependencies do not require AI endpoints |

Metrics are acceptance targets, not measured performance. Record hardware, sample size, limits and commands. Adjust thresholds only with explicit rationale and evidence, not to hide failures.

## CI / release

Use pinned dependency lockfiles and browser versions, lint/type checks, backend and frontend tests, migrations, Compose integration and local Chromium E2E in CI. Add clean/defective fixtures to automated suite. Generate versioned test reports; never upload sensitive traces. A failed gate blocks release. Expand browser/OS matrix after MVP. Record local vs CI vs real target evidence separately.

Evidence levels: D = design only; U = unit/property; I = integration/fixture; C = actual authorized target/client verification; R = reproduced release acceptance. Never infer C from synthetic tests. New functionality needs a relevant regression and negative control. Keep CI artifacts sanitized and retention bounded.


### M2 added controls
TargetPolicy: 51 pure preflight cases cover exact route/method matching, parser ambiguity, unsupported hosts, allowlist validity and unsafe mixed IPv4 sets. No DNS or network access. Independent external egress/authorization tests remain mandatory. UIProbe: 16 pure output controls and one sandboxed static Chromium acceptance case, with two repetitions of four seeded UI candidates, clean/intentional controls, no raw canary leakage, bounded truncation and no routed requests. Local static Chromium control passed without sandbox; reference Docker sandbox gate pending. Future actual run integration must demonstrate finding classification, explicit observation limits, authorized evidence and no false positives in clean controls.


M2.3 TargetPolicy focused suite now includes 34 approval, 15 request admission and 16 transport controls, plus 51 existing scope controls. Locally observed 65 new cases passed (Python 3.13.5, simulated resolution/connection/TLS and HTTP). Real TLS handshake, resolver, trusted store, revocation race, wall-clock deadline and independent network boundary tests remain required. Reference Windows/Docker focused command uses existing TargetPolicy suite; expected 116 cases. Full current development regression expected 287 checks / 236 pytest cases, not observed for this increment.


M2.3 TargetPolicy adds six real loopback TLS/HTTP and thirteen real child lifecycle tests. Local execution observed 19 new and 84 cumulative authorization/admission/transport/TLS/deadline cases passed. OpenSSL CLI is a test-only prerequisite; generate temporary key/cert at test time, no committed credentials. Reference-host TargetPolicy expects 135 cases; full regression expects 287 checks / 255 pytest cases; not executed after this increment. Real external egress, DNS, authorization storage, integrated whole-run deadline and browser boundary gates remain open.


M2.3 persistent configuration: 23 pure model controls passed locally; new Targets suite covers real authenticated PostgreSQL/API/Chromium draft/approval/revocation, environment limits, idempotency, explicit confirmation, stale digest, cross-scope denial, no jobs/no external browser requests and responsive layout. Migration and backup controls extended through schema 11 with nonempty policy table. Expected TargetPolicy 158 cases, Targets 4 checks/1 pytest, full 288 checks/279 pytest; reference host not yet executed.


## M2.3 consolidated target readiness gate — 2026-12-05

Owner requested continued implementation and to be informed only when their action is needed. Reviewed the schema-11 implementation and existing disposable acceptance. Commit 5d25d4b adds focused TargetReadiness: one build and disposable Compose project run TargetPolicy, fingerprint parser, genuine fixture job, Environments (including v9->10->11 historical migration and separate existing v10 nondefault environment), target configuration API/Chromium, and nine-table Backup/restore. Expected 26 script checks, 160 pytest cases (158 policy/model + 1 environment Chromium + 1 target Chromium). This is not full M2 acceptance or an external networking gate. UI now defaults/clamps proposed request limit to selected environment cap, with control for switching environments; explicit SQL timestamp type for approval expiry. Local Python 3.13.5 rerun in /tmp/qaforge-m23: python -m pytest -q -p no:cacheprovider -> 107 passed in 4.95s; configuration model/test git hashes 0b9c827d90005186452275c447aad775ae3a93e4 and 5213a4add1858f49b7848338990059e2c93aa060 match committed files. No local Docker, PostgreSQL, PowerShell or new frontend execution. Real schema-11 validation is the current blocking operator step. Use a detached separate Git worktree at origin/feature/m2-target-config and alternate port 18083, preserving the running schema-10 checkout/dispatcher, credentials, data volume and current branch; do not start Start-M1.ps1 in the validation worktree. Run Test-M1Focused.ps1 -Suite TargetReadiness -Port 18083. No external gateway execution, no persistent upgrade, no merge/tag/release. Next after acceptance: separately enforced gateway/worker network boundary and durable approval-to-run binding.


## M2.3 owner UX feedback — 2026-12-05

Owner screenshot of schema-10 Projects showed all create forms permanently visible and asked to nest Environments under Projects in sidebar, open creation on demand, and locate each environment URL. Commit d9c17e6 on schema-11 feature/m2-target-config separates Projects (project list, current project policy, Manage environments, + New project) and Environments (indented permanent child navigation item, scoped list, selected environment, + New environment, external target records). Creation forms show only on explicit action, with Cancel and hide on successful save, independent project creation vs run budget, existing idempotency guards retained. Target UI uses + Configure URL and Base URL (HTTPS origin), scoped to concrete environment, no default real URL, preserves separate explicit approval and disabled execution. Follow-up moves open forms to top of grid and labels current fixture origin distinctly; new environments configure target URLs after creation (not one atomic create request). Multiple immutable target proposals may exist per environment; no runtime-active external URL yet. Updated dashboard, environment, target and workspace Chromium acceptance for new navigation, hidden forms, cancellation, scope changes and eight menu destinations; TargetReadiness already exercises environment and target controls including project form visibility/cancel. No schema/API/runtime changes in this UX checkpoint; no actual frontend build or browser tests executed by agent. TargetReadiness expected 26 checks / 160 pytest unchanged; run in separate worktree as previously documented, refreshing its detached checkout if created before this change. Full dashboard and full regression still pending. No persistent upgrade or external execution authorized.


GatewayBridge focused gate (feature/m2-target-config): 20 IPC tests + one local separate broker process sandboxed Chromium test under network none, one two-container sandboxed Chromium/internal-only broker gate (22 pytest expected, 2 script checks). Local IPC passed 20/20; managed local Chromium blocked the earlier synthetic navigation before interception. Docker reference gate pending. Full development branch expected 290 script checks / 301 pytest. Separate validation worktree only; no persistent schema change.


## Maintainer GatewayBridge acceptance — 2026-12-05

Owner reported GatewayBridge successful rerun following Windows argv correction fcfc473: 21 pytest passed in 2.34s, separate-container Chromium acceptance 1 passed in 0.68s, broker reported exactly two approved documents, 2 script checks passed in 11.39s. Artifact folder qaforge-m1-focus-0d63c60c in main checkout. Exact checked-out SHA and validation-evidence.json not included in this excerpt; attribute evidence to owner-reported post-fix run, not independently verified revision or cleanup. This establishes controlled separate-container network-none browser/internal fixture broker communication and direct connection denial, not live upstream transport, durable run binding or external target execution. No new persistent migration evidence. Next: integrate stored authorization into durable per-run admission and bounded trusted transport without activating real targets. No release or merge. No repeat GatewayBridge requested solely for this documentation change.


Schema-12 durable admission development branch: 60 local pytest cases observed (38 session + 22 composition, 0.08s). Extended TargetReadiness expects 27 script checks and 220 pytest (218 policy/model + 2 Chromium), plus real DB concurrency, migration v9->10->11->12, ten-table archive/restore with nonempty session ledger and restart fingerprint. These new reference checks are pending. No new release or persistent upgrade acceptance.


Owner schema-12 TargetReadiness at a622d2a passed 27 checks / 220 pytest in 99.15s, actual PostgreSQL and ten-table restoration validated. New TargetPipeline expected 4 script checks / 45 pytest; 44 local pytest observed in 1.24s including real loopback TLS+IPC and real supervised deadline, with synthetic ledger. New actual PostgreSQL + sandboxed Chromium + separate broker integration not yet executed. Reference-host focused command in existing detached validation worktree; no need to rerun old TargetReadiness or migrate persistent DB. Full regression pending.


Owner TargetPipeline accepted at c90d7c0: 4 checks / 45 pytest in 29.45s. New TargetEgress: 27 resolver/binding tests locally passed in 0.07s; 10 gateway composition cases and 1 native NSS control with Docker network none remain unexecuted. Expected 2 checks / 38 pytest, no database or frontend build. Native NSS fixture is local hosts mapping, not live public DNS. No full release acceptance.


Owner TargetEgress passed 38 pytest / 2 checks in 6.52s (revision not printed in excerpt). TargetFirewall: 17 local pytest passed; native disposable namespace before/after sockets and nft kernel counters pending. Expected 2 checks / 17 pytest plus native control. Separate test-only image stage with nftables; normal runtime unchanged. No database or frontend build, no external traffic or host rule modifications. Full milestone acceptance requires this separate gate; no public run yet.


Owner TargetFirewall passed 17 pytest / 2 checks in 17.56s, native counters accepted=8 denied=3 (exact HEAD not printed). TargetConnector focused expected 61 pytest / 1 check; 23 local IPC tests observed, six new composition/TLS tests and related 32 regression tests pending in this slice. No public network, DB or frontend build. Separate native firewall evidence does not establish combined connector provisioning; full acceptance pending.


TargetConnector owner reported 61 pytest / 1 check in 5.91s, exact HEAD not printed. New TargetTopology expected 3 script checks / 1 Chromium pytest plus native connector, upstream, broker and kernel assertions; not executed by agent. Disposable internal networks only, no public DNS/traffic, no repeat backup or readiness required for this focused increment. Full acceptance still pending.


Owner TargetTopology passed 3 checks / 1 Chromium pytest in 45.45s, actual kernel accept=16/drop=3. Schema-13 observation normalizer 20 local cases passed in 0.06s. TargetReports expected 7 checks / 21 pytest: fresh schema, actual controlled Chromium result, trusted import, conflict and project scoping, nonempty archive verification and service restart. Pending Docker run. Historical migration and shared backup regression updated but not included in this focused gate. No production external acceptance.


Owner TargetReports passed 7 checks / 21 pytest in 58.48s, schema-13 nonempty archive restored, source report retained after restart. New TargetReportUI expected 5 checks / 2 Chromium pytest (actual report producer + dashboard reader) and native topology/import controls, no repeated backup. Production build/UI acceptance pending; not executed by agent. Full regression and historical migration pending.


Owner TargetReportUI passed 5 checks in 55.06s (individual pytest summaries/exact HEAD not supplied). New TargetLaunch 27 local pure tests passed in 0.06s; expected 4 focused checks / 27 pytest plus real disposable DB preflight, CLI, concurrent claim and host artifact digest control. Pending reference host; no target network, backup or browser rerun required. Historical schema migration/full acceptance pending.


Owner TargetLaunch passed 4 checks / 27 pytest in 22.2s. TargetProvision: 6 new local stage/load pytest passed (0.05s), 33 including existing manifest tests (0.07s); expected 6 focused checks / 6 pytest plus actual standalone browser, native kernel/TLS/DB and scoped report import. Native new gate pending. No repeated backup or dashboard acceptance, no public routing. Full production lifecycle, historical migration and full regression pending.

Owner reported TargetProvision: 6 focused checks passed in 44.12s and 6 pytest passed in 0.05s, artifacts qaforge-m1-focus-661e1efd in QAForge-durable-validation. Log shows write-once manifest staging, readonly shared configuration, real Chromium, exactly two durable reservations and pinned TLS reads, kernel counters 16 accepted / 3 denied, report import idempotence, changed-report refusal, scope filtering and disposable Compose teardown. Exact tested HEAD and validation-evidence.json were not supplied. Controlled fixture evidence only; not full M1/M2 acceptance or public execution approval.

Actual local Linux CPython 3.13.5 / pytest 9.0.2: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_target_lifecycle.py => 14 passed in 0.60s. Exact local source and test Git blob hashes match bb91de5: 8fe291e38ad267907429c418e8f8af8b1cb7a587 and 45a993964a72f63e16708c5456a6074c0fe8dfd1. Five added supervisor accounting cases and native Docker integration are not locally executed; Docker, PowerShell and full checkout unavailable. TargetLifecycle expected 7 script checks / 38 pytest (14 terminal/socket tests + 24 existing/expanded supervisor tests), followed by controlled Chromium/TLS/PostgreSQL/report gate. TargetProvision now expects 7 checks / 6 pytest if rerun. No need for full acceptance or repeat of prior gates at this checkpoint. Native positive completion must demonstrate that the broker is still running after Chromium exits and closes only after the trusted signal; retain existing topology, firewall and report assertions. Native cancellation and interrupted-host cleanup are not proven by this gate.

### TargetLifecycleBatch — pending reference-host execution

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TargetLifecycleBatch -Port 18084`. Expected 30 checks / 80 pytest: 78 unit and 2 actual Chromium UI tests. Run once in a disposable detached validation worktree. Exercise success, active cancellation, interruption/recovery, second clean report, digest binding, conservative comparison, offline OpenAPI preview, genuine historical migration 9–14, backup-v6 restore and API recreation. 54 local module tests observed; no native gate or frontend build result yet. Preserve full output/artifacts. This gate is not full M2 acceptance.

### TestLibrary focused validation (pending)

Actual local CPython 3.13.5 execution: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_test_library_model.py -> 16 passed in 0.06s. Both locally reconstructed files matched committed Git blobs 9349e44115a2dd9e9f74735d02b08c9b209632d3 and 84f15563f02dc56d9bb804e7049e0b3f711d11bf. These pure tests use explicit stub planners; native exporter, DB, frontend, actual replay and migration/backup gates remain unexecuted locally. Docker and PowerShell unavailable; repository direct clone unavailable, connector commits used.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TestLibrary -Port 18084`. Expected 13 checks / 17 pytest. Native save and export, scope refusal, clean and defective replay, historical migration, nonempty backup and API recreation. No full M2 acceptance claim.

### TestSuites focused validation (pending)

Local pure tests actually executed in a reconstructed isolated directory: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_suite_model.py -> 23 passed in 0.09s. git hash-object matched committed blobs 10feee703f4b69c957da298e0a38cbade80b9f0f and 478f37f05e6bda9c75058a578d92842bcebead0a. No Docker or PowerShell executable in the local environment; frontend build, PostgreSQL and real dispatcher gate remain pending.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TestSuites -Port 18084`. Expected 13 script checks / 24 pytest. Real saved cases, responsive UI, scope refusal, global queue rollback, group idempotency, three real member replays and one queued member cancellation, schema-15 saved case migration, nonempty schema-16 backup restore, API recreation.

### TestRegressions focused validation (pending)

Observed in container CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_regression_model.py -> 30 passed in 0.06s. Both locally reconstructed file hashes match Git blobs 74feab4adfab1677662fdcbabb1b28e0c50c5d98 and f51986d9cfc4cf9d408f9ac104a33c5c3cee1e48. Docker, PostgreSQL and PowerShell not available in local environment; complete TypeScript build and native acceptance not executed.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TestRegressions -Port 18084`. Expected 9 checks / 31 pytest. Controlled clean and defective groups, cancelled control, baseline immutability and scope, responsive UI, historical migration, nonempty backup and API recreation.

### ApiStatusContracts focused validation (pending)

Actually executed locally: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_status_contract.py -> 19 passed in 0.06s. All six reconstructed files matched committed Git blobs: api_status_contract.py 90fb8a03ec77e5d8bcdb352911d3364c338c6be8, test_api_status_contract.py 61255aca73ec8997a9973e8e3495a8c246deba7d, openapi_preview.py d66d0d000f742f4db1930699134e44140770e97a, target_comparison.py 585257f395dbede5fe30c889bb41de09d70aa6f2, target_report.py 98a5e2d1bac5366119fcf647522a7387348c3e9a, target_scope.py 15d50794381059066db3410b359445e0979d960c. Docker and PowerShell not available in local environment; full TypeScript compilation and native integration remain pending.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiStatusContracts -Port 18084`. Expected 10 checks / 20 pytest. One genuine manifest-bound TLS fixture topology, status declaration mismatch, declared error control, invalid and foreign requests, responsive UI, no state mutation. Schema remains 17.

### ApiJsonContracts focused validation (pending)

Observed locally with CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_contract.py -> 25 passed in 0.12s. Actual local HTTP and denied requests, not mocks. Four reconstructed files matched committed Git blobs: api_json_contract.py 91ff39fd2aad0c12afb006dadc8325faa4ddcd2c, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, test_api_json_contract.py 4798bb8aaa8bd5a8c838932877e33580a4dd3dd8. The local process was not run inside Docker network-none; native isolation gate pending. Docker and PowerShell not available locally.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonContracts -Port 18084`. Expected 1 script check / 25 pytest. Run in runtime image with network none; actual clean/defective loopback GETs, unsupported contract rejection, schema/constant/media checks and denied request budget. No DB changes.

### ApiJsonJobs focused validation (pending)

Observed locally in CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_job.py backend/tests/test_api_json_contract.py -> 45 passed in 1.04s (20 new boundary controls plus 25 existing contract controls). All six files matched committed Git blobs; api_json_job.py fd4cf3a2663d4c62f30807cdcf691dd30980e240, test_api_json_job.py 177f3de0fb965a8aa2a1176a90ac76f307542ecb, api_json_contract.py 91ff39fd2aad0c12afb006dadc8325faa4ddcd2c, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, test_api_json_contract.py 4798bb8aaa8bd5a8c838932877e33580a4dd3dd8. The local tests invoke actual loopback HTTP and the completion validator; the supervised CLI, PostgreSQL, PowerShell dispatcher, Docker and full frontend build were not executed here. Reference host validation required.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonJobs -Port 18084`. Expected 13 checks / 47 pytest; same shared dispatcher, actual fixed clean and defective JSON jobs, scoped UI, cancellation, result hashes, migration and restore. Not full acceptance.

### ApiSavedContracts focused validation (pending)

Actually executed locally under CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_saved.py -> 13 passed in 3.42s. All seven reconstructed files matched committed Git blob hashes: api_json_saved.py 21e3880fb65a49e9a5e6320881ec9a77e842f0a6, api_json_job.py fe1487beaa1d6e0e7ac8a0dd70b85772b47d2fd5, api_json_contract.py 91ff39fd2aad0c12afb006dadc8325faa4ddcd2c, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, supervisor.py 99d9161d7d45b29e62b14761d8cd0510c5906276, test_api_json_saved.py 1ae8686c9fb1a0fb63cda8d6a1b9caeff6a6242b. Real HTTP, supervised subprocess and altered input rejection executed. Earlier 45 tests not rerun locally against new code; native gate runs all 58 Python tests plus two Chromium cases. No local Docker/PowerShell/PostgreSQL/full frontend build; native acceptance pending.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiSavedContracts -Port 18084`. Expected 11 checks / 60 pytest. Native scope, immutable identity, actual custom worker outcomes, compatibility, migration and restore. Not full acceptance.

### ApiScalarAssertions focused validation

Observed in CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_api_scalar_rules.py -> 48 passed in 0.62s. All seven reconstructed sources exactly match Git blobs: api_scalar_rules.py e9c947f1b5e7deb23435adbb2148b8ac7d1ec4ab, api_json_contract.py 212957cb751a430893a6183e9fc885f1645ec4e2, api_json_saved.py 21e3880fb65a49e9a5e6320881ec9a77e842f0a6, api_json_job.py fe1487beaa1d6e0e7ac8a0dd70b85772b47d2fd5, api_json_runner.py 4ec5479087d7ff7d291e762e784ed455723490f7, api_json_fixture.py 1bce621332135991456582297dbb9103e38cd698, test_api_scalar_rules.py b8c3a1f795a725df9fafe4cbf53b8fecf836cc7b. Genuine local loopback HTTP and completion validation; previous 58 Python controls not rerun here, Docker/Powershell unavailable. Native focused gate runs all 106 cases under network none; no Compose, DB, migration, backup or browser startup.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiScalarAssertions -Port 18084`. Expected 1 check / 106 pytest; not full acceptance.

### ApiTlsTransport focused validation

Observed locally in CPython 3.13.5: PYTHONPATH=backend python -m pytest -q -p no:cacheprovider backend/tests/test_target_json_gateway.py -> 30 passed in 4.28s. Five genuine TCP/TLS exchanges on loopback with fresh spawned connector processes, actual certificate/hostname/SNI verification, synthetic resolver and trusted test callbacks, private Unix IPC, typed outcome assertions. 18 source/test files matched Git blob hashes (11 target modules, six unchanged API modules, one new test); changed target_transport.py c1a82a44e66fc8b7104f05132f6cba4f8a7b1b14, target_connector.py 0cde0abface60b7131f43720c30972a98e280b77, target_json_gateway.py bda71eb45bab8db136faf058ea75f070e1c34d3a, test_target_json_gateway.py c296a478d720256c4ab9f9e1743b6d183882669e. Native Docker and PowerShell not available locally. Existing static connector/transport controls not rerun here; next focused gate runs the new 30 plus 45 previous tests. No claim of independent firewall, PostgreSQL admission or durable JSON manifest verification in this increment.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiTlsTransport -Port 18084`. Expected 1 check / 75 pytest. Not full acceptance.

### ApiJsonLaunch focused validation

Observed locally: Python 3.13.5 py_compile succeeded for target_json_launch.py and m2_target_json_launch.py; exact reconstructed Git blob hashes d879a77ee0fb991b47f7fab609527f8d0f9baf0a and 1b27ec784319efd834fa9198837f59458bf5437b. Full source checkout unavailable (direct GitHub DNS failed); new pytest cases, PostgreSQL, PowerShell and Docker topology have not been executed locally. The previous owner 75 pytest remain accepted for the prior commit. Do not mark this increment accepted until native evidence is received.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonLaunch -Port 18084`. Expected 8 checks / 78 pytest. No schema change. Not full acceptance.

### ApiTlsReports focused validation

New code and tests were reviewed against the repository. No new pytest, native PostgreSQL, PowerShell, Docker, backup or frontend build was executed locally: direct repository checkout/Docker are unavailable in the current environment. All results for the increment remain pending reference host acceptance; previous 78 pytest accepted only for e169143. No claim of successful schema 20 migration or report persistence yet.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiTlsReports -Port 18084`. Expected 14 checks / 28 pytest. No full milestone claim.

### ApiJsonRecovery focused validation

Implementation and native harness reviewed against GitHub source. New Docker/PowerShell/PostgreSQL recovery gate has not been run locally; previous focused ApiTlsReports evidence applies to 5614528. Existing static recovery profile remains default but its native regression has not been rerun after the helper refactor. Do not mark recovery accepted until owner validation.

Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonRecovery -Port 18084`. Expected 8 checks. No full milestone claim.


### 2026-12-07 — M2.3 controlled host resource intent

Manifest-bound static/JSON disposable launches persist a bounded write-once resource intent (project, profile, session, manifest SHA-256) beside the retained exact manifest before provisioning. Network and local volumes carry the same ownership labels as role containers; recovery cross-checks exact derived names and labels, refuses ambiguous storage before deleting roles, removes exact IDs/names without force-volume or prune, and verifies absence. JSON normal completion and interrupted recovery in both profiles clean storage before trusted verification/recovery; static normal/cancelled cleanup in finally. Legacy nonmanifest path unchanged. New focused TargetStaticRecovery and updated ApiJsonRecovery native gates pending; see HANDOFF.md for commands. Trust model: exclusive cooperative host, intact local files, responsive Docker; no automatic recovery, arbitrary external target, durable helper-container journal or atomic multi-resource cleanup. Docker volume identity is name-based. No schema migration or permission expansion. Owner defers remaining UX polish until final phase.


Static recovery owner acceptance at 72d919cbd3bf4bc89f08ec8cd83fdcc04656cf31: TargetStaticRecovery 7 checks in 76.67s and repeated 7 checks in 62.77s, artifacts qaforge-m1-focus-bc104e68 and qaforge-m1-focus-5c799f0b. Both kernel counters 8 accepted/3 denied, exact resource cleanup and expiry recovery passed. Updated ApiJsonRecovery expected nine checks, pending. Do not repeat static recovery on documentation-only revisions; positive/cancelled and JSON normal completion gates remain pending.


Owner JSON recovery acceptance: ApiJsonRecovery 9 checks in 78.7s, artifact qaforge-m1-focus-e4e94d0f, kernel counters 8 accepted/3 denied, wrong role/storage ownership refused and complete journal cleanup/expiry recovery passed. Exact HEAD not printed; previous checkout 72d919c and intervening documentation-only revision. Both interruption gates accepted as owner evidence. Next TargetLifecycle and ApiJsonLaunch focused normal completion, then cancellation and report persistence regression. No repeat of recovery gates for documentation-only changes.


Owner normal static lifecycle acceptance: TargetLifecycle 8 checks in 55.8s, 78 pytest in 0.83s, artifact qaforge-m1-focus-ee4b831a. Two pinned authorized TLS reads, durable terminal state, firewall counters 16 accepted/3 denied, canonical manifest-bound report retry/scope/tamper checks and successful teardown. Exact tested HEAD not printed; previous confirmed runtime 72d919c with documentation-only successors. Next ApiJsonLaunch, then targeted cancellation and JSON report persistence. No full milestone claim.


### 2026-12-07 — Consolidated M2.3 controlled supervisor and acceptance

Owner prior ApiJsonLaunch PASS: 8 checks / 78 pytest, 57.54s, artifact qaforge-m1-focus-16c3bd08, two pinned reads, kernel 16/3, exact role/storage cleanup and minimized result verification; exact HEAD not in log. New project-scoped Windows mutex coordinates cooperative static/JSON supervisors and explicit recovery across checkouts. Transient init/certificate/stage/firewall containers have exact names/ownership labels and participate in journal cleanup before storage. Standalone recovery requires explicit interrupted confirmation and exact disposable project, session, profile and digest; optional expired ledger transition only after resource absence, exact Compose API project/service/ID, canonical manifest decode and existing DB expiry checks. Shared CLI is trusted local only; no new execution permission. Native TargetHostRecovery simulates killed independent PowerShell supervisor with partial provisioned resources, validates exclusive lock, wrong digest, cleanup retry and unrelated volume preservation. Single Test-M2.3.ps1 executes 14 controlled stages with clean SHA, logs, result/evidence cross-check, exact project-prefixed/registered job absence after teardown and fail-fast summary; optional cold build and watchdog. On watchdog failure child termination does not prove Docker cleanup. Native acceptance pending. Full host/daemon/power loss, general production provisioning, per-call Docker responsiveness and real authorized staging pilot remain separate open gates. No public traffic or schema changes.


### Consolidated runner first attempt and result-capture correction

Owner first batch exact 487811efbf08141b1e92192215177d5f00cc89b0: TargetHostRecovery child 5 checks / 21.24s, qaforge-m1-focus-beba460f; parent rejected combined exit/result gate, batch m2-3-acceptance-a60f2ceebd654118873d9e2f653d184b, 13 later stages not run. Exit code and result existence absent from supplied log; suspected Windows PowerShell process-handle issue. Explicit -File child wrapper, retained process handle, separate result and exit diagnostics, focused summary after record creation and bounded stderr preview. No acceptance checks relaxed. Native repeat pending. See HANDOFF.md.


### 2026-12-07 — Controlled M2.3 batch acceptance

Owner native Windows Git Bash/PowerShell Docker Desktop output at exact 6d6d5d49222b809c6966c5a3845fa56c4a5dbfc2: PASS 14/14 controlled M2.3 stages, 120 script checks (overlap possible), zero failed stages, post-teardown record for every stage and aggregate provenance checks passed. Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084`. Batch artifact m2-3-acceptance-d3460a5dc0cd42c3a7df5a3dad2e1983/summary.json. Sum of printed stage durations 813.25s (not measured wall-clock total). Summary JSON and full pytest logs not supplied; do not infer aggregate pytest counts. Earlier runner failure superseded by successful corrected run; exact original root cause remains unconfirmed. No production release, external staging pilot, full daemon/power-loss recovery or generalized production provisioner acceptance. No rerun for this documentation-only checkpoint. See HANDOFF.md and PROGRESS.md for remaining work and detailed per-stage results.


### 2026-12-07 — Controlled host hardening and provisioning review

New controlled host-hardening candidate after the owner accepted exact 6d6d5d4 (14 stages, 120 checks). bdb4b2c adds selected-journal reconciliation: Reconcile-M2ControlledRun.ps1 is read-only by default, derives exact project/session/profile/digest from the operator-selected intact journal, validates retained manifest and independent Docker ownership labels/names under the project mutex, and requires explicit -ConfirmInterrupted before deleting exact resources; optional -RecoverExpiredSession uses existing exact Compose API and expiry-only ledger transition. It can be called from a new PowerShell process after supervisor loss; no automatic recovery, daemon restart or power-loss acceptance. c4a79fd moves manifest broker supervision (fresh exact claim, bounded spawn child, terminal accounting, no direct transport) into reusable target_roles.py and adds operator-facing Invoke-M2ControlledRun.ps1 for fixed static/JSON disposable profiles, wrapping existing actual fixture runs and recording provenance/cleanup summaries. 321bc4d routes static/JSON topology Docker commands, staging stdin, terminal controls and reconciliation through a Windows native adapter with argument quoting, asynchronous pipe capture and monotonic timeout (ordinary calls 20s, readiness probes 5s, attached run/start/wait up to 120s). Timeout kills the client only; daemon action may remain in flight and cleanup is not proved. Output limit is checked after capture, not a hard in-memory cap. Image builds/outer Compose and legacy unrelated scripts still use existing watchdogs, not universal per-call deadlines. 5777a0d adds read-only static provisioning review bound to the exact fresh manifest and public firewall rule hash, role isolation/mount/credential requirements, explicit false kernel/image verification and external execution; no provisioning or route activation. Native tests exercise review with synthetic logical address only. The consolidated script now contains 15 stages (adds TargetLifecycle; TargetLifecycle and ApiTlsReports go through the operator command), expands TargetHostRecovery with stdout/stderr/exit, ASCII stdin, quoting, timeout and journal inspection/reconciliation controls, and adds blocked-stdin watchdog control. No DB schema/API permission expansion, persistent workspace changes or public target execution. Native acceptance pending on the exact new candidate; prior 14/14 result applies to 6d6d5d4 only. Run Test-M2.3.ps1 once (15 controlled stages); see HANDOFF.md for commands and limitations. No general production provisioning or external authorization is asserted.


### 2026-12-07 — Native syntax preflight

Owner run at exact 6cb974c91c3e201b1481a93607f0ac7ae04a6375, Test-M2.3.ps1 -Port 18084, batch m2-3-acceptance-dda8fca7056e4877b09a965f139e8915: first 8/15 stages passed (55 script checks), including TargetHostRecovery 13, TargetReadiness 27, GatewayBridge 2, TargetPipeline 4, TargetEgress 2, TargetFirewall 2, TargetConnector 1, TargetLaunch 4. Stage 9 TargetReports ran 20 successful pytest then failed parsing TargetTopologyAcceptance.ps1 (unexpected closing brace line 893), no stage result; stages 10–15 not run. Root cause confirmed by repository comparison: JavaScript string replacement interpreted PowerShell regex closing dollar/apostrophe as the replacement suffix token, duplicating remaining file on two edits (362 -> 662 -> 1226 lines counting split entries). Reconstructed single complete body from first 362 lines of 321bc4d, corrected both literal anchored SHA-256 regexes, restored provisioning review block via literal slicing. Structural check: 371 non-terminal-newline lines, one core function, no raw docker.exe in topology file. New Test-PowerShellSyntax.ps1 uses native Parser.ParseFile on every tracked .ps1/.psm1/.psd1; aggregate runner records syntax_preflight before any Docker stage, fails with file/line diagnostics and leaves stages not_run. No acceptance or security criteria relaxed; no native parser or Docker execution available here. Full corrected batch required on new exact revision. Earlier 14/14 result at 6d6d5d4 remains valid for that revision only.


### 2026-12-07 — Host hardening consolidated acceptance

Owner native Windows Git Bash/PowerShell Docker Desktop output at exact 50fb62aaca0b5f6b4f7ac344316de5b7d70ad13e: PowerShell syntax preflight PASS (42 tracked files); 15/15 controlled stages PASS, 136 script checks (overlap possible), zero failed stages, post-teardown evidence and aggregate provenance checks passed. Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084`. Batch artifact m2-3-acceptance-dce0f748dd1e4e1fb0642e82dc31b07d/summary.json. Sum of printed stage durations 1046.56s (not measured wall-clock total). Static operator summary controlled-run-9fd72b2490754ade845a68b6d5461f10/summary.json; JSON operator summary controlled-run-10d933f5a6c5419e829246c72d98ca7b/summary.json. Prior 6cb974c parse failure superseded by successful corrected run. Summary JSON and full pytest logs not supplied, aggregate pytest count unknown. Controlled acceptance only: generalized production provisioner, independent real-destination egress, actual daemon/OS/power-loss validation and explicitly authorized staging pilot remain open. No external traffic or production release accepted.
No rerun for documentation-only changes. See HANDOFF.md and PROGRESS.md for details.


### 2026-12-08 — Northstar Test Lab

Owner requested a fictional web application instead of the live personal-data application. Added independent Northstar Test Lab in backend/testlab: stdlib HTTP server, clean/defective versions, four linked HTML routes (/, /catalog, /orders, /support), two JSON endpoints, disabled support form, all writes denied, no database, no credentials and no outbound connections. compose.testlab.yaml publishes only localhost 3101/3102, separate Compose project and no volumes; do not expose externally. Added native TargetLab gate: genuine HTTP smoke tests, then separate TLS lab process per variant on existing manifest-owned internal topology with separate QAForge disposable projects, exact four-path budget, private certificate, actual Chromium, durable reservations, independent kernel firewall and strict SNI/GET sequence. Clean expected all 200; defective expected 200,404,500,200. Observations not confirmed findings. Fixture-only logical example.com mapping retained; no public traffic, arbitrary target launcher, external DNS or private IP exception. Added TargetLab as stage 16 of future consolidated Test-M2.3.ps1. Existing 15-stage result remains prior evidence. Focused TargetLab is immediate next operator gate; no full repeat for this increment. Native Windows/Docker execution not available to assistant; source inspected only unless separately recorded. No schema or persistent workspace mutation.


### 2026-12-09 — Standalone lab port allocation

Owner reports existing applications on the originally proposed ports 3101/3102. The supplied process table lists names/PIDs, not socket bindings; other occupied ports are unknown. Changed both optional standalone Compose publications from fixed host ports to `127.0.0.1::8080`, delegating available-port allocation to Docker rather than guessing or stopping existing services. Retrieve actual ports with `docker compose -p qaforge-testlab -f compose.testlab.yaml port clean 8080` and the corresponding defective command. The isolated TargetLab gate uses private networks and no target host-port publication; its disposable API port 18084 is unchanged and must still be free. No existing application, database, schema, tunnel or accepted runtime changed. Compose syntax/binding behavior on the Windows reference host is not executed here; optional standalone start is not a prerequisite for the pending focused gate.


### 2026-12-09 — TargetLab focused acceptance

Owner native Windows Git Bash/PowerShell 5.1 and Docker Desktop Linux TargetLab acceptance at exact 22de8b8127c17777f659811aba02fcf11a96151d (2026-12-09). Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TargetLab -Port 18084`. Artifact `qaforge-m1-focus-c1d4d0de`. PASS: 17 script checks in 109.11s, 4 pytest in 1.16s including actual fixture import, 42 tracked PowerShell files parsed, schema 9–20 fingerprint parser. Both independent clean and defective Northstar instances completed four approved HTTPS GETs each, exact pinned TLS dials and SNI, four durable reservations and completed session per variant, independent kernel counters 32 accepted / 3 denied per variant. Clean observed [200,200,200,200], defective [200,404,500,200] for /, /catalog, /orders, /support. Persisted minimized report digests clean `1271bc114922e9761998c03d83fda6a24d57712b0cbd875b59d12f08d0920912`, defective `5895784c0d047fd34cd17ec3dfecc29b471984f1a557cc928c8c37eb86f22558`; exact manifest retry accepted, alternate/omitted manifest and changed report denied, scopes isolated. Outer Compose API/db/volume/networks removed; focused completion reported. No independent aggregate batch teardown record or artifact contents supplied beyond console. Prior missing-import failure superseded by successful corrected run; original stderr not supplied. Git repeatedly warns 'unable to find all commit-graph files' but fetch/checkout and validation succeeded; not a QAForge runtime failure, investigate Git metadata separately if needed. No optional standalone Compose dynamic-port startup demonstrated, no real customer data or public destination contacted. HTTP observations are not confirmed findings; integrated JSON lab assertions, generalized production provisioning, external staging and daemon/OS/power-loss acceptance remain open. No full 16-stage matrix run on this revision; previous 15-stage acceptance applies to 50fb62a only. Documentation-only update, no new schema or runtime changes.


### 2026-12-09 — Controlled dashboard lab dispatch

2026-12-09 — Controlled Northstar dashboard launch candidate. Explicit fixed-profile scoped request creates immutable one-use approval using existing schema-20 tables; two reserved .example identities cannot be configured/approved through ordinary external target endpoints. The existing Windows workspace dispatcher claims only these requests, coordinates with existing fixture jobs via host mutex, holds durable active marker before provisioning, uses unique disposable journal-owned resources and immutable lab worker image, private TLS certificate/hostname, internal-only kernel-filtered connector, network-none Chromium. Only trusted broker joins selected workspace storage network. Reports saved only after verified exact cleanup and only if revocation did not win the environment lock; no synthetic expected-status assertions in operator report import. UI Environments contains fixed-profile launch, polling history, request usage, cancel and Reports -> Static observations location. Queued cancellation revokes immediately, running cancellation publishes trusted terminal markers when host can prove it; other interruption/unknown outcome retains marker and blocks dispatch, explicitly restart from original checkout using Start-M1.ps1 -RecoverInterruptedLab after stopping old supervisor and ensuring Docker stable. Recovery verifies marker, scope, manifest and exact ownership; no broad deletion, no relaunch, no budget refund. Added native TargetLab gate extension: existing two isolated lab variants, actual browser queues clean/defective plus cancelled third in nondefault environment, external/ordinary approval isolation and idempotency controls, same local dispatcher processes two, synthetic retained pre-provision marker blocks dispatch and explicit recovery revokes without session, real persisted report dashboard and independent resource absence. Active cancellation/daemon restart/power loss not exercised by this gate. No migration or new fixed ports; general external provisioning, actual external pilot, independent production egress and M2.4 remain open. No assistant Windows/Docker execution; test expectations only. Run one focused suite TargetLab, not the entire 16-stage matrix.
