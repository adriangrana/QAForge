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

Maintainer requested completing work in milestone batches and giving one executable acceptance command rather than individual intermediate tests. Controlled supervisor now serializes static and JSON fixture launches and explicit recovery by a project-scoped Windows mutex across checkouts. Transient init/certificate/staging/firewall helpers get exact names and session ownership labels and are removed before namespace holders and storage. Manifest static role waits are bounded (Docker responsiveness still required). Explicit Recover-M2ControlledResources.ps1 reopens journal and refuses concurrent owner, wrong digest or non-disposable project. Optional -RecoverExpiredSession uses exact running disposable Compose API identity and shared Python CLI; verifies whole-resource absence before existing expiry-only ledger transition. Both genuine static/JSON interrupted gates exercise shared ledger recovery. New TargetHostRecovery kills an independent PowerShell child after partial labelled provisioning, tests concurrent exclusion and wrong digest refusal, removes orphaned helper/network/volume, retries cleanup and checks unrelated volume remains. This simulates loss of the host supervisor process, not Docker daemon/OS/power loss. No auto-resume, no full production launcher, no real public transport enabled. Owner first batch at exact 487811efbf08141b1e92192215177d5f00cc89b0: TargetHostRecovery 5 checks in 21.24s, artifact qaforge-m1-focus-beba460f. Parent rejected stage 1 at combined exit-code/result-presence check, batch m2-3-acceptance-a60f2ceebd654118873d9e2f653d184b. No acceptance of full stage by parent; other 13 stages not run. Raw child output shows no explicit functional failure. Exact exit code and result-file presence not supplied; suspected Windows PowerShell process handle/exit-code capture, not established root cause. Runner now launches explicit -File child entry, retains native process handle before wait, separates unknown/nonzero exit and missing result diagnostics, prints focused summary after post-teardown evidence, preserves raw stderr locally. No weakened checks or runtime change. Retest single batch on corrected revision.

## Next operator action — Git Bash on Windows

One controlled acceptance command for the batch. Keep persistent installation running. Before switching, inspect status; if dirty, stop and preserve local changes.

```bash
cd ~/Documents/Repository/QAForge-durable-validation
git fetch origin
git status --short
git switch --detach origin/feature/m2-durable-admission
git rev-parse HEAD
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M2.3.ps1 -Port 18084
```

The runner uses 14 sequential focused stages on unique disposable projects, cached builds by default; optional -ColdBuild and -StageTimeoutSeconds (default 1800 per stage). It requires a clean checkout, records exact SHA, per-stage logs, validation-evidence.json hash, script check counts, durations and a post-teardown resource absence check. Stops on first failure, leaves later stages not_run. summary.json in artifacts/m2-3-acceptance-<id> is the handoff; report the summary and failing stage log if applicable, never tokens or private manifests. Watchdog stops only its child PowerShell and marks failure; Docker work may remain, do not infer cleanup or rerun blindly. No production port 18080, no automatic persistent startup or migration. No claim of full milestone closure from this controlled batch.

## Next development priorities

1. Validate the entire controlled candidate with the single batch. Fix failures, rerun affected gates and then final batch on exact clean revision. Keep remaining visual polish deferred.
2. General production provisioner, independent real-destination egress verification, bounded Docker CLI and daemon/power-loss reconciliation are still open. Explicit local recovery is not auto-recovery. No authorized staging destination has been provided. Document and validate those gates before enabling any external execution; do not treat synthetic example.com mappings as permission.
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
