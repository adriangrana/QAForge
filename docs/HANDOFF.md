# QAForge — current maintainer handoff

Last updated: 2026-12-07. Rolling snapshot, not historical log. At every checkpoint update this file and append evidence to [PROGRESS.md](PROGRESS.md). Follow [AGENTS.md](../AGENTS.md).

## Current checkpoint

- Milestone: M2.3 controlled host lifecycle and recovery. Owner confirmed updated persistent application starts and supplied UI screenshots; remaining UX polish deferred to final phase by owner. M0 demo validated; M1 functional acceptance history (273 checks) but formal closure remains open; M2 incomplete; M3/M4 planned.
- Development branch: feature/m2-durable-admission. Last UI runtime candidate: c701959da4744e1e3e94f350e3c1a8ad0366dc4c. Host resource journal runtime candidate: 72d919cbd3bf4bc89f08ec8cd83fdcc04656cf31 (exact owner-tested HEAD for static recovery).
- Database schema: 20 (19 fingerprinted tables). No migrations in this UI/identity increment.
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

Manifest-bound static/JSON disposable topologies persist a write-once host resource intent before provisioning. Private manifest hash and session are checked; exact names are derived from validated profile/project, and network/volumes share role ownership labels. Cleanup reopens the intent, cross-checks name/label identities and refuses conflicting storage before deleting roles. Exact container IDs and network ID, exact local volume names only, non-force removal, verified absence and idempotent retry. JSON success and interrupted static/JSON recovery use this cleanup before verification/recovery acknowledgement; static successful/cancelled cleanup is in finally. Legacy nonmanifest fixture unchanged. No general production launcher, automatic recovery, external execution or schema changes. Trusted exclusive host, responsive Docker and intact local manifest/journal required. Owner TargetStaticRecovery PASS twice at exact 72d919c: 7 checks in 76.67s (qaforge-m1-focus-bc104e68) and 7 checks in 62.77s (qaforge-m1-focus-5c799f0b). Both retained one consumed attempt, blocked premature recovery, verified role/network/five-volume cleanup twice, kernel counters 8 accepted/3 denied and terminal expired failure. Owner ApiJsonRecovery PASS: 9 checks in 78.7s, artifact qaforge-m1-focus-e4e94d0f; kernel counters 8 accepted/3 denied; wrong role and storage digest denied, exact resource cleanup retried, expired session failed idempotently with no refund/relaunch/report. JSON output does not print HEAD; preceding checkout was 72d919c and intervening cd88f39 documentation-only. Owner TargetLifecycle PASS: 8 script checks in 55.8s, 78 pytest in 0.83s, artifact qaforge-m1-focus-ee4b831a. Two authorized TLS reads, coordinated terminal decisions, kernel counters 16 accepted/3 denied, report import idempotence, exact manifest binding and scope isolation, normal resource cleanup passed. Report digest bd8d681dd97fff892af79c6f3233a0021630d2a8a4fd9aa1795f7e888388ff77. Exact tested HEAD not printed; prior confirmed runtime 72d919c with documentation-only successors. JSON normal completion and cancellation regressions still pending.

## Next operator action — Git Bash on Windows

Use disposable validation worktree; keep persistent application running. Inspect local status before switching and stop if dirty.

```bash
cd ~/Documents/Repository/QAForge-durable-validation
git fetch origin
git status --short
git switch --detach origin/feature/m2-durable-admission
git rev-parse HEAD
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite ApiJsonLaunch -Port 18084
```

Both interrupted recovery gates and normal static lifecycle passed; no rerun needed for documentation-only changes. Next normal manifest-bound JSON launch regression; retain exact HEAD, output and artifacts. Cancellation and JSON report persistence regressions remain separate follow-ups. No restart of persistent application for these tests.

## Next development priorities

1. Resource-intent interrupted recovery passed on both profiles and normal static lifecycle passed; validate normal JSON completion and static cancellation regression. Record exact SHA and artifacts, correct failures. Remaining UX polish deferred at owner request; functional UI regressions still required for behavior changes.
2. Extend host lifecycle into a general trusted supervisor with exclusive ownership, crash/restart reconciliation, handling transient helper containers, partial failure and bounded Docker responsiveness. Verify live upgrade fingerprint log or record absence.
3. Narrowly authorized read-only staging pilot only after independent egress/scope and lifecycle gates pass. No public traffic until then.
4. M2.4: authorized test identities, secret references, authentication/reset adapters and generalized SPA exploration.
5. Complete M2.5/2.6/2.7: build-aware regressions on real staging, constrained general API contracts, finding lifecycle and comparative reporting. Formal M1/M2 closure before M3.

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
