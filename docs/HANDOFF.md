# QAForge — current maintainer handoff

Last updated: 2026-12-07. Rolling snapshot, not historical log. At every checkpoint update this file and append evidence to [PROGRESS.md](PROGRESS.md). Follow [AGENTS.md](../AGENTS.md).

## Current checkpoint

- Milestone: M2 controlled development, UI/UX consolidation and workspace hardening. M0 demo validated; M1 functional acceptance history (273 checks) but formal closure remains open; M2 incomplete; M3/M4 planned.
- Development branch: feature/m2-durable-admission. Latest runtime implementation candidate: c701959da4744e1e3e94f350e3c1a8ad0366dc4c. Later documentation-only revisions may be above this commit; record actual tested HEAD.
- Database schema: 20 (19 fingerprinted tables). No migrations in this UI/identity increment.
- Original checkout: QAForge; persistent Docker project qaforge-m1-local, dashboard port 18080. Linked validation worktree: QAForge-durable-validation, focused test port 18084. Do not assume live checkout has been switched.
- Owner reported successful schema 11 -> 20 isolated rehearsal at bc3e267e0b61b060dbd88e4ae3233bda922378da and persistent dashboard startup after using original credentials. Final live fingerprint PASS output not supplied; do not claim independent live integrity verification. Preserve original backup, configuration and artifacts privately.
- No external/public targets enabled, no merge/tag/release, no GitHub Actions requested. Product runtime remains LLM-free.

## Implemented since last validated runtime

| Commit | Work | Acceptance |
| --- | --- | --- |
| 033ced9 | API testing catalog, on-demand JSON editor, separate launch form and history table, responsive fields | Owner ApiSavedContracts PASS (11 checks / 60 pytest); remaining API UI gates pending |
| e2740aa | Original Git common directory for persistent config/artifacts; linked worktrees refused by default | Host-only Windows PASS (6/6); full launcher integration pending |
| c701959 | On-demand suite creation, library/regression fields, checkbox layout fix, expanded acceptance | Owner reports all requested tests passed; detailed TestSuites log and exact SHA not supplied |

Owner reported all six host-only Test-M1LocalWorkspace checks passed on Windows PowerShell via Git Bash; exact tested HEAD not included in the output. Owner supplied full ApiSavedContracts log: 11 checks in 69.04s, 58 Python tests (2.11s), two Chromium cases (2.57s and 1.66s), artifact qaforge-m1-focus-c81ee45b. Exact tested HEAD not printed; cached frontend build. Owner subsequently stated all tests passed and requested persistent startup. Treat the requested TestSuites gate as owner-reported PASS without counts/timing/artifact/HEAD; no assertion that every optional follow-up or full regression was executed. Earlier focused fixture acceptance includes ApiJsonRecovery (8 checks at a7de0dc), ApiTlsReports (14 checks, 28 pytest at 5614528), ApiSavedContracts (11 checks, 60 pytest at 229ce33), TestSuites (13 checks, 24 pytest; exact SHA not supplied). These results belong to earlier revisions and are not acceptance of current HEAD.

## Next operator action — Git Bash on Windows

Owner reports all requested tests passed and requests persistent application startup. Stop current foreground launcher with Ctrl+C after active work is complete; allow its normal container shutdown. Use original QAForge checkout, not validation worktree. Check local status before switching; stop if changes exist.

```bash
cd ~/Documents/Repository/QAForge
git fetch origin
git status --short
git switch --detach origin/feature/m2-durable-admission
git log -1 --oneline
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Start-M1.ps1
```

Open http://127.0.0.1:18080/ with the local operator token; do not share the token. If database already has schema 20, no new migration or verified-backup argument is required. If the launcher refuses startup or requests an upgrade, stop and inspect; never bypass the guard or change credentials/volume. Record actual startup result and exact HEAD, then review updated UI. No claim that persistent launch of this candidate has already succeeded.

## Next development priorities

1. Record operator results with exact SHA and artifact reference, correct failures and finish visual review. Verify live upgrade fingerprint log or record its absence.
2. Finish relevant UI regressions; review tables, responsive layouts, empty/loading/error states and common navigation; avoid mock data and unnecessary placeholders.
3. Return to M2.3: general trusted host lifecycle, durable resource ownership/recovery journal, static recovery regression after shared helper refactor, narrowly authorized read-only staging pilot. No public traffic until independent egress/scope and lifecycle gates pass.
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
