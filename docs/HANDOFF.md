# QAForge — current maintainer handoff

Last updated: 2026-12-07. Rolling snapshot, not historical log. At every checkpoint update this file and append evidence to [PROGRESS.md](PROGRESS.md). Follow [AGENTS.md](../AGENTS.md).

## Current checkpoint

- Milestone: M2.3 controlled host lifecycle and recovery. Owner confirmed updated persistent application starts and supplied UI screenshots; remaining UX polish deferred to final phase by owner. M0 demo validated; M1 functional acceptance history (273 checks) but formal closure remains open; M2 incomplete; M3/M4 planned.
- Development branch: feature/m2-durable-admission. Last UI runtime candidate: c701959da4744e1e3e94f350e3c1a8ad0366dc4c. Prior resource journal runtime: 72d919cbd3bf4bc89f08ec8cd83fdcc04656cf31 (exact owner-tested static recovery). New controlled supervisor and batch: c23852c and 47b8c77 plus batch hardening in the revision containing this handoff. Record actual tested HEAD from summary.json.
- Database schema: 20 (19 fingerprinted tables). No migrations in this controlled supervisor increment.
- Original checkout: QAForge; persistent Docker project qaforge-m1-local, dashboard port 18080. Linked validation worktree: QAForge-durable-validation, focused test port 18084. Owner confirmed updated application starts; exact persistent HEAD and live fingerprint log not supplied.
- Owner reported successful schema 11 -> 20 isolated rehearsal at bc3e267e0b61b060dbd88e4ae3233bda922378da and persistent dashboard startup after using original credentials. Final live fingerprint PASS output not supplied; do not claim independent live integrity verification. Preserve original backup, configuration and artifacts privately.
- No external/public targets enabled, no merge/tag/release, no GitHub Actions requested. Product runtime remains LLM-free.

## Implemented since last validated runtime

| Commit | Work | Acceptance |
| --- | --- | --- |
| 033ced9 | API testing catalog, on-demand JSON editor, separate launch form and history table, responsive fields | Owner ApiSavedContracts PASS (11 checks / 60 pytest); remaining API UI gates pending |
| e2740aa | Original Git common directory for persistent config/artifacts; linked worktrees refused by default | Host-only Windows PASS (6/6); full launcher integration pending |
| c701959 | On-demand suite creation, library/regression fields, checkbox layout fix, expanded acceptance | Owner reports all requested tests passed; detailed TestSuites log and exact SHA not supplied |

Owner reported all six host-only Test-M1LocalWorkspace checks passed on Windows PowerShell via Git Bash; exact tested HEAD not included in the output. Owner supplied full ApiSavedContracts log: 11 checks in 69.04s, 58 Python tests (2.11s), two Chromium cases (2.57s and 1.66s), artifact qaforge-m1-focus-c81ee45b. Exact tested HEAD not printed; cached frontend build. Owner subsequently stated all tests passed and requested persistent startup. Treat the requested TestSuites gate as owner-reported PASS without counts/timing/artifact/HEAD; no assertion that every optional follow-up or full regression was executed. Earlier focused fixture acceptance includes ApiJsonRecovery (8 checks at a7de0dc), ApiTlsReports (14 checks, 28 pytest at 5614528), ApiSavedContracts (11 checks, 60 pytest at 229ce33), TestSuites (13 checks, 24 pytest; exact SHA not supplied). These results belong to earlier revisions and are not acceptance of current HEAD.

## M2.3 current increment — resource intent and recovery

Manifest-bound static/JSON disposable topologies persist a write-once host resource intent before provisioning. Private manifest hash and session are checked; exact names are derived from validated profile/project, and network/volumes share role ownership labels. Cleanup reopens the intent, cross-checks name/label identities and refuses conflicting storage before deleting roles. Exact container IDs and network ID, exact local volume names only, non-force removal, verified absence and idempotent retry. JSON success and interrupted static/JSON recovery use this cleanup before verification/recovery acknowledgement; static successful/cancelled cleanup is in finally. Legacy nonmanifest fixture unchanged. No general production launcher, automatic recovery, external execution or schema changes. Trusted exclusive host, responsive Docker and intact local manifest/journal required. Owner TargetStaticRecovery PASS twice at exact 72d919c: 7 checks in 76.67s (qaforge-m1-focus-bc104e68) and 7 checks in 62.77s (qaforge-m1-focus-5c799f0b). Both retained one consumed attempt, blocked premature recovery, verified role/network/five-volume cleanup twice, kernel counters 8 accepted/3 denied and terminal expired failure. Owner ApiJsonRecovery PASS: 9 checks in 78.7s, artifact qaforge-m1-focus-e4e94d0f; kernel counters 8 accepted/3 denied; wrong role and storage digest denied, exact resource cleanup retried, expired session failed idempotently with no refund/relaunch/report. JSON output does not print HEAD; preceding checkout was 72d919c and intervening cd88f39 documentation-only. Owner TargetLifecycle PASS: 8 script checks in 55.8s, 78 pytest in 0.83s, artifact qaforge-m1-focus-ee4b831a. Two authorized TLS reads, coordinated terminal decisions, kernel counters 16 accepted/3 denied, report import idempotence, exact manifest binding and scope isolation, normal resource cleanup passed. Report digest bd8d681dd97fff892af79c6f3233a0021630d2a8a4fd9aa1795f7e888388ff77. Exact tested HEAD not printed; prior confirmed runtime 72d919c with documentation-only successors. Owner ApiJsonLaunch PASS: 8 script checks in 57.54s, 78 pytest in 2.73s, artifact qaforge-m1-focus-16c3bd08, two ordered pinned reads, kernel 16 accepted/3 denied, role/network/volume absence before exact minimized verification, static import denied. Exact SHA not in log; previous confirmed runtime 72d919c with documentation-only successors. These results precede the new supervisor.

## M2.3 batch candidate

Maintainer requested completing work in milestone batches and giving one executable acceptance command rather than individual intermediate tests. Controlled supervisor now serializes static and JSON fixture launches and explicit recovery by a project-scoped Windows mutex across checkouts. Transient init/certificate/staging/firewall helpers get exact names and session ownership labels and are removed before namespace holders and storage. Manifest static role waits are bounded (Docker responsiveness still required). Explicit Recover-M2ControlledResources.ps1 reopens journal and refuses concurrent owner, wrong digest or non-disposable project. Optional -RecoverExpiredSession uses exact running disposable Compose API identity and shared Python CLI; verifies whole-resource absence before existing expiry-only ledger transition. Both genuine static/JSON interrupted gates exercise shared ledger recovery. New TargetHostRecovery kills an independent PowerShell child after partial labelled provisioning, tests concurrent exclusion and wrong digest refusal, removes orphaned helper/network/volume, retries cleanup and checks unrelated volume remains. This simulates loss of the host supervisor process, not Docker daemon/OS/power loss. No auto-resume, no full production launcher, no real public transport enabled. Owner first batch at exact 487811efbf08141b1e92192215177d5f00cc89b0: TargetHostRecovery 5 checks in 21.24s, artifact qaforge-m1-focus-beba460f. Parent rejected stage 1 at combined exit-code/result-presence check, batch m2-3-acceptance-a60f2ceebd654118873d9e2f653d184b. No acceptance of full stage by parent; other 13 stages not run. Raw child output shows no explicit functional failure. Exact exit code and result-file presence not supplied; suspected Windows PowerShell process handle/exit-code capture, not established root cause. Runner now launches explicit -File child entry, retains native process handle before wait, separates unknown/nonzero exit and missing result diagnostics, prints focused summary after post-teardown evidence, preserves raw stderr locally. No weakened checks or runtime change. Corrected batch accepted. Owner native Windows Git Bash/PowerShell Docker Desktop output at exact 6d6d5d49222b809c6966c5a3845fa56c4a5dbfc2: PASS 14/14 controlled M2.3 stages, 120 script checks (overlap possible), zero failed stages, post-teardown record for every stage and aggregate provenance checks passed. Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084`. Batch artifact m2-3-acceptance-d3460a5dc0cd42c3a7df5a3dad2e1983/summary.json. Sum of printed stage durations 813.25s (not measured wall-clock total). Summary JSON and full pytest logs not supplied; do not infer aggregate pytest counts. Earlier runner failure superseded by successful corrected run; exact original root cause remains unconfirmed. No production release, external staging pilot, full daemon/power-loss recovery or generalized production provisioner acceptance.

## Current acceptance checkpoint

Owner native Windows Git Bash/PowerShell Docker Desktop output at exact 6d6d5d49222b809c6966c5a3845fa56c4a5dbfc2: PASS 14/14 controlled M2.3 stages, 120 script checks (overlap possible), zero failed stages, post-teardown record for every stage and aggregate provenance checks passed. Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084`. Batch artifact m2-3-acceptance-d3460a5dc0cd42c3a7df5a3dad2e1983/summary.json. Sum of printed stage durations 813.25s (not measured wall-clock total). Summary JSON and full pytest logs not supplied; do not infer aggregate pytest counts. Earlier runner failure superseded by successful corrected run; exact original root cause remains unconfirmed. No production release, external staging pilot, full daemon/power-loss recovery or generalized production provisioner acceptance.

The previous accepted controlled candidate remains 6d6d5d49222b809c6966c5a3845fa56c4a5dbfc2; the new candidate is not yet accepted. Keep persistent installation intact and preserve artifacts privately.

## Current implementation block — native deadline, reconciliation and operator launch

New controlled host-hardening candidate after the owner accepted exact 6d6d5d4 (14 stages, 120 checks). bdb4b2c adds selected-journal reconciliation: Reconcile-M2ControlledRun.ps1 is read-only by default, derives exact project/session/profile/digest from the operator-selected intact journal, validates retained manifest and independent Docker ownership labels/names under the project mutex, and requires explicit -ConfirmInterrupted before deleting exact resources; optional -RecoverExpiredSession uses existing exact Compose API and expiry-only ledger transition. It can be called from a new PowerShell process after supervisor loss; no automatic recovery, daemon restart or power-loss acceptance. c4a79fd moves manifest broker supervision (fresh exact claim, bounded spawn child, terminal accounting, no direct transport) into reusable target_roles.py and adds operator-facing Invoke-M2ControlledRun.ps1 for fixed static/JSON disposable profiles, wrapping existing actual fixture runs and recording provenance/cleanup summaries. 321bc4d routes static/JSON topology Docker commands, staging stdin, terminal controls and reconciliation through a Windows native adapter with argument quoting, asynchronous pipe capture and monotonic timeout (ordinary calls 20s, readiness probes 5s, attached run/start/wait up to 120s). Timeout kills the client only; daemon action may remain in flight and cleanup is not proved. Output limit is checked after capture, not a hard in-memory cap. Image builds/outer Compose and legacy unrelated scripts still use existing watchdogs, not universal per-call deadlines. 5777a0d adds read-only static provisioning review bound to the exact fresh manifest and public firewall rule hash, role isolation/mount/credential requirements, explicit false kernel/image verification and external execution; no provisioning or route activation. Native tests exercise review with synthetic logical address only. The consolidated script now contains 15 stages (adds TargetLifecycle; TargetLifecycle and ApiTlsReports go through the operator command), expands TargetHostRecovery with stdout/stderr/exit, ASCII stdin, quoting, timeout and journal inspection/reconciliation controls, and adds blocked-stdin watchdog control. No DB schema/API permission expansion, persistent workspace changes or public target execution.

Owner run at exact 6cb974c91c3e201b1481a93607f0ac7ae04a6375, Test-M2.3.ps1 -Port 18084, batch m2-3-acceptance-dda8fca7056e4877b09a965f139e8915: first 8/15 stages passed (55 script checks), including TargetHostRecovery 13, TargetReadiness 27, GatewayBridge 2, TargetPipeline 4, TargetEgress 2, TargetFirewall 2, TargetConnector 1, TargetLaunch 4. Stage 9 TargetReports ran 20 successful pytest then failed parsing TargetTopologyAcceptance.ps1 (unexpected closing brace line 893), no stage result; stages 10–15 not run. Root cause confirmed by repository comparison: JavaScript string replacement interpreted PowerShell regex closing dollar/apostrophe as the replacement suffix token, duplicating remaining file on two edits (362 -> 662 -> 1226 lines counting split entries). Reconstructed single complete body from first 362 lines of 321bc4d, corrected both literal anchored SHA-256 regexes, restored provisioning review block via literal slicing. Structural check: 371 non-terminal-newline lines, one core function, no raw docker.exe in topology file. New Test-PowerShellSyntax.ps1 uses native Parser.ParseFile on every tracked .ps1/.psm1/.psd1; aggregate runner records syntax_preflight before any Docker stage, fails with file/line diagnostics and leaves stages not_run. No acceptance or security criteria relaxed; no native parser or Docker execution available here. Full corrected batch required on new exact revision. Earlier 14/14 result at 6d6d5d4 remains valid for that revision only.

No native Windows PowerShell, Docker or PostgreSQL available to assistant; source inspected only, no new test execution claimed. Production generalized provisioning/activation, actual daemon/OS/power-loss proof and independently authorized staging pilot remain open. No target permission inferred from fixture data.

## Next operator action — Git Bash on Windows

Run the single consolidated acceptance entry point. Inspect local status; stop if dirty. Keep persistent application running.

```bash
cd ~/Documents/Repository/QAForge-durable-validation
git fetch origin
git status --short
git switch --detach origin/feature/m2-durable-admission
git rev-parse HEAD
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084
```

Expected syntax preflight PASS before stage 1, then 15/15 controlled stages only; exact check counts from native execution, not assumed. The runner retains summary.json, per-stage logs and post-teardown evidence, stops on first failure. Send summary or final console output; no separate operator launch or recovery test needed. If a timeout occurs, do not assume resource absence or repeat blindly; inspect retained journal and daemon state first. No new schema migration.

Standalone operator commands (not additional required tests):

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Invoke-M2ControlledRun.ps1 -Profile static -Port 18084 -ConfirmControlledFixture
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Invoke-M2ControlledRun.ps1 -Profile json -Port 18084 -ConfirmControlledFixture
```

For interrupted disposable runs, select exact private journal path; default inspection is read-only. Add -ConfirmInterrupted only after confirming the prior supervisor stopped; optional -RecoverExpiredSession additionally attempts the expiry-only DB transition using the exact running disposable API. No blanket cleanup or persistent workspace mutation.

## Next development priorities

1. Validate new controlled block with the single 15-stage gate; fix any native failure. The generalized production provisioner is not yet implemented: read-only role/firewall review and reusable broker are inputs to it, not runtime activation. Need actual independent public-egress enforcement and host/daemon/power-loss validation; no authorized staging destination supplied. Do not treat synthetic example.com mappings as permission.
2. Run consolidated regression after substantive changes; authorized staging pilot only after explicit scope/authorization and safety gates. Keep visual polish deferred.
3. M2.4: authorized test identities, secret references, authentication/reset adapters and generalized SPA exploration.
4. Complete M2.5/2.6/2.7: build-aware regressions on real staging, constrained general API contracts, finding lifecycle and comparative reporting. Formal M1/M2 closure before M3.

## Reference documents

- [Progress and evidence history](PROGRESS.md)
- [Milestone roadmap](IMPLEMENTATION_PLAN.md)
- [Functional requirements](REQUIREMENTS.md)
- [Architecture](ARCHITECTURE.md)
- [Security](SECURITY.md)
- [Validation gates](VALIDATION_PLAN.md)
- [Backup and migration procedures](M1_BACKUP.md)
- [M1 closure gaps](M1_CLOSURE_REVIEW.md)

Known limitations: separate independent clones are not isolated by the linked-worktree guard; direct Compose commands are outside that guard; controlled fixtures do not establish authorized real-target operation. No estimates of percentage completion constitute acceptance.
