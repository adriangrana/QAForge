# M1 logical backup and restore verification

This workflow operates on the fixed-fixture PostgreSQL database. The backup is not an export for public sharing. It contains complete persisted project/report/job/evidence data. Store the folder in a private location and copy it to a separate protected drive for disaster recovery.

## Prerequisites

Drain the queue and reconcile any expired leases; finish or cancel active jobs. Stop the foreground dispatcher and all old dispatchers. Stop the API, but leave the database running. No other local writer may change the database during the backup. Use PowerShell from the repository root with the usual Compose project configuration. If Start-M1.ps1 was stopped with Ctrl+C, it also stopped PostgreSQL, so start only the DB. Do not start a dispatcher while maintaining this workspace.

For the existing local workspace, the following loads its local credentials into environment variables without printing them:

```powershell
$config = Get-Content -Raw -LiteralPath .\artifacts\m1-local\local-config.json | ConvertFrom-Json
$env:QAFORGE_DB_PASSWORD = $config.db_password
$env:QAFORGE_API_TOKEN = $config.api_token
$env:QAFORGE_API_PORT = '18080'
docker compose -f compose.m1.yaml -p qaforge-m1-local stop api
docker compose -f compose.m1.yaml -p qaforge-m1-local up -d --wait db
```

Use the currently compatible source database image/configuration; before changing the pinned image of an existing workspace, back up using its currently working image and Compose definition. Do not blindly start a different PostgreSQL major version over an existing volume.

## Create and verify

```powershell
$backup = .\scripts\Backup-M1.ps1 -Project qaforge-m1-local -BackupRoot .\artifacts\backups
$verified = .\scripts\Test-M1Backup.ps1 -Folder $backup.folder
$verified | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
```

A successful backup contains database.dump and manifest.json. The verification command checks the archive digest before starting a fresh network-isolated database, restores it transactionally, compares seven complete table fingerprints and migration versions, and removes only its disposable container and anonymous volume. It does not replace the source database. Preserve the archive and manifest together. A failed operation is not a verified backup, even if an incomplete archive exists.

Resume the normal workspace after maintenance. Clear the credentials from the maintenance shell or close it. Do not share the archive, local-config.json or credentials.

## Scope and limitations

Only the qaforge database is included; host files, unimported PNGs, local configuration, roles and global database settings are outside this dump. Preserve these independently and protect credentials. This tests logical restoration with the same locally available PostgreSQL image, not recovery of a permanent workspace, in-place restore, cross-version compatibility, an offsite copy or encrypted backup storage. No automatic backup scheduling or deletion. A matching SHA-256 does not authenticate an untrusted archive. Never restore archives from untrusted sources. For actual recovery, keep the original volume intact and plan restoration into a new workspace with verified image/schema compatibility before switching over. The verification command deliberately cannot target an existing database.


## Development branch schema 10 compatibility

On feature/m2-environments the logical backup manifest is qaforge-m2-backup-v2 for schema 10; it includes fixture_environments as an eighth table. The verifier recognizes both v9 qaforge-m1-backup-v1 and v10 qaforge-m2-backup-v2, validates exact supported schema and table set, compares all row hashes and restores only into a fresh isolated database. A v9 backup is verified as v9, never automatically migrated during verification. The existing persistent workspace must be backed up and verified while quiescent before any schema upgrade. Do not switch a persistent schema-10 volume back to M1 code expecting schema 9; use disposable test projects until acceptance. Actual v10 restore and existing-archive compatibility remain pending Windows/Docker execution.


## Maintainer focused Backup and Dashboard acceptance — 2026-12-05

Owner supplied reference-host Windows/Docker Desktop logs after fast-forward 8842d15..f3f7c6f on feature/m2-environments. Backup: 11 script checks passed in 41.44s; artifacts qaforge-m1-focus-b4cce5ad. Real completed form-enabled defective run 3ef81609-9af3-4291-8e7a-b059dbebc868 with stored evidence. Backup refused running API, verified archive SHA-256, included all eight schema-10 tables, restored transactionally into fresh isolated PostgreSQL with exact matching row fingerprints including report JSON and PNG bytes, rejected corrupt archive before restoration, left source unchanged, restarted original API with report/job intact. Disposable resources removed. Dashboard: 5 script checks passed in 40.65s; Chromium 1 passed in 2.85s; artifacts qaforge-m1-focus-faec1ba9. Real defective and clean form jobs 2f349f97-606b-4543-9fa1-6541f35ed6ac and 89e5ac19-edb0-4f94-a597-0e4b3e1a8b69 completed and evidence verified/stored; sidebar workspace control passed; disposable resources removed. Both passed v9/v10 fingerprint parser on PowerShell 5.1.26100.10068. Cached builds, not cold builds. All five focused M2 development suites now passed, plus prior full M1 rerun. These are owner-reported I-level fixture controls, not full M2 acceptance or external target permission. Actual validation-evidence.json and backup manifest/verification files were not supplied. Next: full development-branch regression (expected 287 script checks / 171 pytest cases), then verified pre-upgrade backup of quiescent persistent M1 workspace before starting schema 10. Separate historical v9 archive restore on M2 and persistent upgrade remain unverified. No runtime changes, merge, release or change in external-target policy.


## Maintainer full M2 development-branch regression — 2026-12-05

Owner supplied complete Windows/Docker Desktop log after fast-forward f3f7c6f..f22d997. `M2 environment regression (includes M1): 287 checks passed.` Artifacts qaforge-m1-test-fc76205b. Observed pytest counts: 108+13+14+1+4+1+5+8+9+5+2+1 = 171 passed; no pytest failures reported. Cached builds, not a cold build. One-second cooperative deadline EPIPE=False, worker report available. Controlled cyclic fixture 13 states/28 transitions (84/83 actions/requests clean, 92/91 defective). Three-run resource profile: peak cgroup memory 216399872 bytes, 2 GiB limit, failcnt delta zero, 51130 artifact bytes; not general scaling evidence. Real live Chromium cancellation and container removal acknowledged in 1.585s; dispatcher-loss recovery passed, orphan removed, interrupted job quarantined. Form, replay, generated exports, project/environment policy, consolidated UI, v9->10 genuine-history migration, retention and schema-10 eight-table backup/restore passed. Expected negative controls rejected. Two final cleanup diagnostics report already absent environment-job containers; disposable Compose services, volume and networks removed. Cleanup diagnostic noise remains to improve separately; no rerun of suite requested solely for this. This is I-level reference-host fixture regression for current M2 slices, not full M2 roadmap completion, external authorization or independent release evidence. validation-evidence.json was not provided. Next: quiesce persistent local workspace, create and verify schema-9 backup with compatible existing PostgreSQL image using schema-aware M2 scripts, preserve local config/host artifacts privately, and review result before starting M2 on that volume. No merge/tag/release or external execution authorized. M1 remaining technical and formal decisions unchanged.


## Maintainer persistent pre-upgrade backup verified — 2026-12-05

Owner supplied verification JSON from the existing local M1 workspace backup workflow using schema-aware M2 scripts. Schema qaforge-m1-backup-verification-v1, versions 1..9, verified=true, container_removed=true. Archive SHA-256 d2a6763b82ca90e01cec15cd767d8edca0c90b40deae9ced9f2da5adca75f07e. Restored row counts: fixture_projects 1, fixture_jobs 11, fixture_runs 11, fixture_evidence 14, fixture_job_events 33, fixture_job_activity 472, qaforge_migrations 9. All seven restored table fingerprints reported matching. This verifies schema-9 archive restoration using the M2-compatible verifier and supplies a pre-upgrade recovery point; backup folder and raw archive remain with owner, not committed. Keep archive, manifest, verification, original host artifacts and local credentials privately. Owner can now start M2 on quiescent local workspace and inspect schema 10 plus preserved history; actual persistent migration and visual review remain pending. Do not start schema-9 code on schema-10 volume. No external target permission, merge, tag or release. No runtime changes.


## Maintainer local M2 startup confirmation — 2026-12-05

After the verified schema-9 pre-upgrade backup and instructions to start the M2 branch against the existing local workspace, the maintainer confirmed that it works. Owner-reported startup success; no screenshot, post-upgrade schema query, row fingerprints or independent confirmation of every historical record was supplied. The pre-upgrade backup remains the recovery point. Do not start M1 schema-9 code against the upgraded volume. Current M2 environment and recent-insights increments have passed disposable focused and full regression; external execution, integrated UI findings, authentication, saved suites/builds and regression engine remain pending. No merge, release or change in authorization policy.


## Maintainer persistent M2 visual and history check — 2026-12-05

Owner shared two screenshots of the upgraded persistent local Overview. Default fixture / Synthetic fixture shows 11 recent jobs, zero active and 11 saved reports, matching pre-upgrade backup counts. Default fixture / dev shows zero jobs and reports, and the breadcrumb and environment selector update correctly. These observations confirm visible historical counts and environment-filtered Overview on the actual local workspace; they do not prove all historical row hashes or evidence individually, nor exhaustive visual acceptance. Both screens retain the controlled fixture origin and explicitly state external targets disabled. Visual follow-ups: distinguish effective environment policy from project policy, add actual authorized environment origins only when execution safety gates are met, add quality metrics and unambiguous date formatting. No runtime changes, release or authorization expansion. Next development priority remains independently enforced egress and explicit target authorization, then UI candidate integration and test library/regressions.


## Schema 11 target configuration development branch
On feature/m2-target-config the verifier supports schemas 9, 10 and 11. Schema-11 manifest qaforge-m2-backup-v3 and verification qaforge-m2-backup-verification-v3 include target_read_policies, with exact nine-table fingerprint. No existing records rewritten by migration 011. Before upgrading the persistent workspace, pass disposable Targets, Environments and Backup gates and verify a fresh quiescent schema-10 archive. Never downgrade a schema-11 volume to schema-10 runtime. Target origins/routes/approval records are private backup contents; no credentials should be entered. Actual schema-11 restore and migration pending reference-host execution.


## M2.3 consolidated target readiness gate — 2026-12-05

Owner requested continued implementation and to be informed only when their action is needed. Reviewed the schema-11 implementation and existing disposable acceptance. Commit 5d25d4b adds focused TargetReadiness: one build and disposable Compose project run TargetPolicy, fingerprint parser, genuine fixture job, Environments (including v9->10->11 historical migration and separate existing v10 nondefault environment), target configuration API/Chromium, and nine-table Backup/restore. Expected 26 script checks, 160 pytest cases (158 policy/model + 1 environment Chromium + 1 target Chromium). This is not full M2 acceptance or an external networking gate. UI now defaults/clamps proposed request limit to selected environment cap, with control for switching environments; explicit SQL timestamp type for approval expiry. Local Python 3.13.5 rerun in /tmp/qaforge-m23: python -m pytest -q -p no:cacheprovider -> 107 passed in 4.95s; configuration model/test git hashes 0b9c827d90005186452275c447aad775ae3a93e4 and 5213a4add1858f49b7848338990059e2c93aa060 match committed files. No local Docker, PostgreSQL, PowerShell or new frontend execution. Real schema-11 validation is the current blocking operator step. Use a detached separate Git worktree at origin/feature/m2-target-config and alternate port 18083, preserving the running schema-10 checkout/dispatcher, credentials, data volume and current branch; do not start Start-M1.ps1 in the validation worktree. Run Test-M1Focused.ps1 -Suite TargetReadiness -Port 18083. No external gateway execution, no persistent upgrade, no merge/tag/release. Next after acceptance: separately enforced gateway/worker network boundary and durable approval-to-run binding.


## Maintainer TargetReadiness acceptance — 2026-12-05

Owner provided complete Windows/Docker Desktop log for detached validation worktree at 015ad9577aed902f9484f398f7dc2b98b3b48cf1, separate from persistent schema-10 installation. TargetReadiness: 26 checks passed in 86.5s, 158 policy/model pytest passed in 3.56s, environment Chromium 1 passed in 2.20s, target configuration Chromium 1 passed in 2.04s (160 total). Artifact folder qaforge-m1-focus-826a1342. Cached worker dependencies, successful frontend production build. Fingerprint parser supported schemas 9/10/11. Genuine fixture runs, scoped history, replay, service recreation, v9->10->11 historical migration and existing v10 environment preservation passed. Nine-table archive including approved target record verified/restored with matching fingerprints, corruption rejected, source history and target policy survived API restart. Disposable containers, networks and volume removed. This is owner-reported integration evidence for exact revision 015ad95; validation-evidence.json not supplied. Subsequent UX commits d9c17e6 and 0dea40f were NOT included in the tested revision. New sidebar/form behavior remains unvalidated; refresh detached worktree and run focused Targets and Environments, not full TargetReadiness. No persistent schema upgrade until UX checks and fresh verified schema-10 backup. No external runtime approval, merge or release.


## Maintainer focused UX acceptance — 2026-12-05

Owner provided complete Windows/Docker Desktop logs at detached worktree revision 864e7d5c24f7521b3df3852b18559e8e511dde05. Targets: 4 checks passed in 33.27s, Chromium 1 passed in 2.21s, artifacts qaforge-m1-focus-5f3d70c4. Environments: 16 checks passed in 60.45s, Chromium 1 passed in 2.33s, artifacts qaforge-m1-focus-bce5de7d. Frontend production build passed. Updated Environments navigation, hidden creation forms/cancel, target URL configuration and approval, budget scoping and history controls exercised. Schema 9->10->11 migration again passed; disposable containers, networks and volumes removed. Earlier 015ad95 TargetReadiness supplies backend/backup evidence. These focused results are not exhaustive visual review, full regression at current revision or external runtime authorization. Full project-create Dashboard acceptance remains pending. Next: quiesce persistent schema-10 installation and verify a fresh backup using schema-aware scripts before upgrading to 11. No merge, release or persistent migration performed by agent.


Schema 12 on feature/m2-durable-admission adds target_read_sessions as tenth table, manifests qaforge-m2-backup-v4 and qaforge-m2-backup-verification-v4. Verifier continues to accept 9/10/11. Migration/restore controls updated, actual acceptance pending. Do not start schema-12 runtime against persistent workspace until disposable gate and fresh verified backup; never downgrade a migrated volume.


Owner schema-12 disposable restore acceptance passed at a622d2a: 27 checks, 220 pytest, all ten table fingerprints matched, session ledger retained after restart. New static pipeline does not change schema. Persistent backup and upgrade still require explicit owner evidence; do not downgrade a migrated volume.


Schema 13 development adds target_static_reports as eleventh table, backup manifest qaforge-m2-backup-v5 and verification qaforge-m2-backup-verification-v5, backwards verifier support 9–12. Nonempty actual observation archive gate pending; history migration and shared backup regression pending. No persistent upgrade approved.


Owner TargetReports fresh schema-13 nonempty actual controlled observation archive restore verified and original report preserved after API restart. Historical migration and shared backup regression remain pending; no persistent schema-13 upgrade authorized. Dashboard slice unchanged schema.

### Schema 14 development checkpoint

Migration 014 adds nullable launch_manifest_sha256 to existing target_read_sessions; no new table, eleven fingerprinted tables. New backup manifest qaforge-m2-backup-v6 and verification qaforge-m2-backup-verification-v6; existing schema 9–13 archives remain supported. Old unbound sessions retain NULL and historical reports are preserved. Open target sessions block backup. TargetLifecycleBatch includes historical migration, nonempty schema-14 restore and API recreation; native acceptance pending. No persistent schema upgrade authorized.

### Schema 15 development checkpoint

Migration 015 adds fixture_saved_tests as the twelfth table with scoped source FK. Backup manifest qaforge-m2-backup-v7, verification qaforge-m2-backup-verification-v7, backwards verifier support schemas 9–14. Owner schema-14 batch backup/migration accepted; schema-15 nonempty backup/migration remains pending. No persistent upgrade approved.

### Schema 16 development checkpoint

Migration 016 adds fixture_test_suites, fixture_suite_members, fixture_suite_runs and fixture_suite_run_jobs; sixteen fingerprinted tables, backup-v8 and verification-v8, backwards support schemas 9–15. Native migration preserves a real schema-15 saved test and creates empty suite tables; native backup gate restores nonempty suites and linked jobs. Owner schema-15 TestLibrary acceptance passed; schema-16 native gate pending. No persistent upgrade approved.

### Schema 17 development checkpoint

Migration 017 adds nullable build_ref on fixture_suite_runs and fixture_regression_baselines as seventeenth table. Backup-v9 and verification-v9, backward support schemas 9–16. Historical suite retains NULL label. Owner schema-16 TestSuites gate passed; schema-17 native backup/migration gate pending. No persistent upgrade authorized.

### Schema 18 development checkpoint

Migration 018 adds job_kind, api_contract_sha256, api_result and api_result_sha256 to fixture_jobs; historical jobs remain browser kind with NULL API fields. Seventeen fingerprinted tables, backup-v10 and verification-v10; backward support for schemas 9–17. Native migration and nonempty JSON job archive verification pending. No persistent upgrade approved.

### Schema 19 development checkpoint

Owner reported ApiJsonJobs PASS: 45 focused Python tests in 1.30s, queue Chromium test in 2.15s, persisted result Chromium test in 1.85s, 13 script checks in 78.01s, artifact qaforge-m1-focus-a78499ef. Genuine browser source and clean/defective fixed JSON jobs, queued cancellation, exact digests, schema 9–18 migration, nonempty backup/restore and API recreation verified. This is focused owner evidence, not full M1/M2 acceptance.

Schema 19 introduces fixture_api_contracts and nullable fixture_jobs.api_saved_contract_id with composite scope and digest FK. Prior jobs retain NULL binding and existing hashes. Eighteen fingerprinted tables, backup-v11 and verification-v11; backward support for schemas 9–18. Native schema 19 migration and nonempty catalog/linked jobs restore pending. No persistent installation upgrade approved.

### Schema 19 disposable acceptance recorded

Owner ApiSavedContracts PASS at exact HEAD 229ce33: 58 Python tests in 2.35s and two native Chromium cases in 3.46s and 2.26s; 11 script checks in 303.37s; artifact qaforge-m1-focus-ca5303ff. Native frontend build, canonical save and scoped refusal, queued cancellation, actual saved health contract clean value_mismatch and defective matched (one GET each), built-in clean 3 matched, exact result hashes, schema 9–19 historical migration including built-in API result, nonempty backup-v11 restore and API recreation all verified. Not full M1/M2 acceptance.

No new migration for scalar assertions. Persistent upgrade remains unauthorized pending its own verified backup and explicit approval.

### Schema 20 development checkpoint

Migration 020 introduces target_json_reports, no changes to historical session rows. Nineteen fingerprinted tables, backup-v12 / verification-v12; prior schema mappings preserved. Native schema 19->20 migration, actual report archive restore and API recreation pending. No upgrade of persistent installation approved.

### Schema 20 disposable acceptance recorded

Owner ApiTlsReports PASS at exact HEAD 5614528: 27 Python cases in 0.53s and one native UI case in 2.75s; 14 script checks in 118.88s; artifact qaforge-m1-focus-faedfe39. Real two-read isolated TLS topology and kernel counters, idempotent minimized report import, wrong/partial/changed report refusal, responsive scoped UI, genuine v19->v20 migration, exact nonempty backup-v12 fingerprint restoration and API recreation verified. Report SHA-256 2d6c0c13d651d42e100ea708dcff7ba8ad356f780857cb0087efc05df1e277a4. Focused acceptance only.

Recovery increment has no schema changes. No persistent installation upgrade approved.

### 2026-12-07 — Local startup incident and schema 11 to 20 rehearsal

Owner ApiJsonRecovery PASS at a7de0dc: 8 script checks in 69.58s, artifact qaforge-m1-focus-fb8c26e4, one admitted read retained, kernel counters 8 accepted/3 denied, wrong ownership refused, exact role cleanup and expired failure recovery. Focused acceptance only. Static recovery regression after shared helper refactor still pending.

Persistent local startup incident: owner logs show PostgreSQL password authentication failure before migrations. Compose containers received credentials matching the validation checkout rather than the original checkout; Start-M1.ps1 previously used caller CWD. Original volume retained, original checkout fcfc473, schema 11 confirmed. Owner independently verified logical schema-11 archive SHA-256 d82effc916944b34a595da7d018a4a9fe953ab12d720ba278a1bff35828061f7, 44823 bytes, backup-verification-v3, verified/container_removed true, exact restored row fingerprints. This does not yet authorize live upgrade.

Start-M1 now anchors checkout/config/build/dispatch paths to the script directory; refuses generating a missing configuration when the persistent volume exists; starts DB alone without recreation, checks TCP service-address authentication before API startup, rejects newer DB schema and refuses persistent schema upgrades absent an exact trusted local rehearsal. It acquires startup dispatcher mutex, rejects an already running API, aligns container environment only after preflight, prints failed API startup logs, and checks live upgraded fingerprints against rehearsal before dispatch. Current explicit upgrade path only supports 11->20. Test-M1Upgrade restores the exact backup in a uniquely named network-none database, verifies all schema-11 fingerprints, starts the actual candidate API in its isolated network namespace with generated temporary credentials and no published port, then compares historical data byte-equivalent row fingerprints (projecting only the five new job columns, separately checking expected default/NULL), requires all new tables empty and exact schema 20, and removes only temporary resources. On success writes local upgrade-verification.json bound to backup hash and clean checkout commit. Guard also compares live schema-11 fingerprints with archive, and resulting live schema-20 fingerprints with rehearsal. Trusted operator evidence, not cryptographic authorization; direct Compose commands are outside this script guard. Docker/PowerShell not available in assistant environment; native rehearsal/startup controls pending. No change to persistent installation or schema in this commit.

Reference rehearsal: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Upgrade.ps1 -Folder <absolute backup folder>`.


### 2026-12-07 — Persistent workspace identity

The launcher now resolves the original Git checkout through the common .git directory and retains that checkout's artifacts/m1-local/config and artifact paths. The actual code, migrations and Compose build still follow the executing checkout. Linked worktrees require explicit -AllowLinkedWorktree; their private stale local-config.json is never selected. Existing-volume missing-config refusal, TCP authentication, schema checks and exact rehearsal remain unchanged. Back up from the original checkout with compatible source code; never copy credentials to a validation checkout. This does not isolate independent clones or change the fixed Docker project name. Host-only Test-M1LocalWorkspace.ps1 verifies path resolution without accessing Docker or real credentials; native PowerShell acceptance pending.


### 2026-12-07 — Host-only identity gate passed

Owner reported all six Test-M1LocalWorkspace.ps1 checks passed under Windows PowerShell from Git Bash. Exact tested HEAD not included. This validates temporary Git worktree resolution, explicit opt-in and stale config refusal without Docker or real database access. Full persistent launcher integration and final live upgrade fingerprints remain unconfirmed. No credentials, backups or volumes modified by this gate.


### 2026-12-07 — Saved-contract UI focused regression on schema 20

Owner ApiSavedContracts log: 11 checks passed in 69.04s, 60 executed pytest cases passed, artifact qaforge-m1-focus-c81ee45b. Genuine historical migration 9 through 20, nonempty schema-20 backup/restore of saved contract and bound execution history, API recreation and disposable cleanup passed. Exact tested HEAD not supplied. This is disposable fixture evidence, not proof of persistent live upgrade fingerprints; no live volume changes authorized.
