# Northstar — QAForge Test Lab

A separate fictional shop, no real users, database, external services or persistent volumes. The clean and defective versions differ only in fixed response behavior. Run manually on the Windows reference host in Git Bash:

```bash
docker compose -p qaforge-testlab -f compose.testlab.yaml up -d --build --wait
```

Docker assigns available host ports automatically. Both services retain internal port 8080 and are published only on 127.0.0.1. Retrieve the actual addresses after startup:

```bash
docker compose -p qaforge-testlab -f compose.testlab.yaml port clean 8080
docker compose -p qaforge-testlab -f compose.testlab.yaml port defective 8080
```

Open each returned address with the `http://` prefix. Assigned ports can change when containers are recreated; query again instead of assuming a fixed URL. Do not reuse the original 3101/3102 suggestions: those are occupied by unrelated owner applications.

Stop only this standalone lab project: `docker compose -p qaforge-testlab -f compose.testlab.yaml down`.

| Path | Clean | Defective |
| --- | --- | --- |
| / | 200 | 200 |
| /catalog | 200 | 404 |
| /orders | 200 | 500 |
| /support | 200 | 200 |
| /api/products | valid stock | negative stock |
| /api/summary | available true | available false |

No POST/PUT/PATCH/DELETE; sample form disabled. No private data or actual purchasing. Don't publish with Cloudflare.

## Isolated QAForge pilot

`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TargetLab -Port 18084`

The suite first performs native PowerShell syntax preflight, then runs its own lab servers on disposable internal networks with ephemeral TLS, fixed fixture logical address mapping, exact path approvals and independent firewall, then persists observed statuses in separate disposable QAForge scopes. Does not use the manually published local ports, does not contact example.com or public DNS, does not enable public target execution. Keeps reports in artifacts. A real independent application process is exercised, but the boundary remains controlled. Future authentication, writes, dynamic navigation, actual external provisioner and API JSON pilot are separate work. Native focused acceptance passed at exact 22de8b8 (17 script checks, 4 pytest, 109.11s); see recorded evidence below.


## Native pilot failure diagnostics

Owner native TargetLab run (2026-12-09; exact HEAD not printed, follows e82a27d instructions), artifact qaforge-m1-focus-fbd64f0c: PowerShell syntax 42 tracked files passed, fingerprint parser schema 9–20 passed, both application HTTP variants and write denial passed (3 pytest, 0.61s), manifest staging and read-only provisioning review passed. Then bounded Docker command failed exit 1; stdout/stderr and precise command were not shown. Outer Compose API/db/volume/networks removed, no complete focused acceptance or independent final split-resource absence record. Source inspection at e82a27d identifies an unconditional module-level NameError: target_split_topology.py constructs LAB_SCOPE using ProposedReadScope without importing it. This would cause the first baseline invocation to exit 1, consistent with the console, but original traceback not supplied; exact runtime cause remains to be verified by rerun. Added missing import, native fixture import/scope regression to the existing test_testlab.py smoke suite, and retained stdout/stderr for the fixed synthetic baseline probe in split-baseline.log before cleanup. No general stderr dumping, no new route/network permissions or port changes. No full matrix rerun needed yet; rerun TargetLab only. Native Windows/Docker execution not available to assistant.


### 2026-12-09 — TargetLab focused acceptance

Owner native Windows Git Bash/PowerShell 5.1 and Docker Desktop Linux TargetLab acceptance at exact 22de8b8127c17777f659811aba02fcf11a96151d (2026-12-09). Command: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite TargetLab -Port 18084`. Artifact `qaforge-m1-focus-c1d4d0de`. PASS: 17 script checks in 109.11s, 4 pytest in 1.16s including actual fixture import, 42 tracked PowerShell files parsed, schema 9–20 fingerprint parser. Both independent clean and defective Northstar instances completed four approved HTTPS GETs each, exact pinned TLS dials and SNI, four durable reservations and completed session per variant, independent kernel counters 32 accepted / 3 denied per variant. Clean observed [200,200,200,200], defective [200,404,500,200] for /, /catalog, /orders, /support. Persisted minimized report digests clean `1271bc114922e9761998c03d83fda6a24d57712b0cbd875b59d12f08d0920912`, defective `5895784c0d047fd34cd17ec3dfecc29b471984f1a557cc928c8c37eb86f22558`; exact manifest retry accepted, alternate/omitted manifest and changed report denied, scopes isolated. Outer Compose API/db/volume/networks removed; focused completion reported. No independent aggregate batch teardown record or artifact contents supplied beyond console. Prior missing-import failure superseded by successful corrected run; original stderr not supplied. Git repeatedly warns 'unable to find all commit-graph files' but fetch/checkout and validation succeeded; not a QAForge runtime failure, investigate Git metadata separately if needed. No optional standalone Compose dynamic-port startup demonstrated, no real customer data or public destination contacted. HTTP observations are not confirmed findings; integrated JSON lab assertions, generalized production provisioning, external staging and daemon/OS/power-loss acceptance remain open. No full 16-stage matrix run on this revision; previous 15-stage acceptance applies to 50fb62a only. Documentation-only update, no new schema or runtime changes.


## Dashboard launch (candidate, native acceptance pending)

2026-12-09 — Controlled Northstar dashboard launch candidate. Explicit fixed-profile scoped request creates immutable one-use approval using existing schema-20 tables; two reserved .example identities cannot be configured/approved through ordinary external target endpoints. The existing Windows workspace dispatcher claims only these requests, coordinates with existing fixture jobs via host mutex, holds durable active marker before provisioning, uses unique disposable journal-owned resources and immutable lab worker image, private TLS certificate/hostname, internal-only kernel-filtered connector, network-none Chromium. Only trusted broker joins selected workspace storage network. Reports saved only after verified exact cleanup and only if revocation did not win the environment lock; no synthetic expected-status assertions in operator report import. UI Environments contains fixed-profile launch, polling history, request usage, cancel and Reports -> Static observations location. Queued cancellation revokes immediately, running cancellation publishes trusted terminal markers when host can prove it; other interruption/unknown outcome retains marker and blocks dispatch, explicitly restart from original checkout using Start-M1.ps1 -RecoverInterruptedLab after stopping old supervisor and ensuring Docker stable. Recovery verifies marker, scope, manifest and exact ownership; no broad deletion, no relaunch, no budget refund. Added native TargetLab gate extension: existing two isolated lab variants, actual browser queues clean/defective plus cancelled third in nondefault environment, external/ordinary approval isolation and idempotency controls, same local dispatcher processes two, synthetic retained pre-provision marker blocks dispatch and explicit recovery revokes without session, real persisted report dashboard and independent resource absence. Active cancellation/daemon restart/power loss not exercised by this gate. No migration or new fixed ports; general external provisioning, actual external pilot, independent production egress and M2.4 remain open. No assistant Windows/Docker execution; test expectations only. Run one focused suite TargetLab, not the entire 16-stage matrix.


### Native dashboard report selection gate

2026-12-09 — Owner native TargetLab run at exact 926026acb3bd5cb2c1b0d83ee6bcd9a8d833e43a on Windows PowerShell 5.1.26100.10248 / Docker Desktop Linux. Artifact qaforge-m1-focus-aa56e819. 27 PASS console lines (not a completed aggregate script check count). PowerShell syntax 43 files, frontend/API image build and health, fingerprint schemas 9–20, 5 pytest (1.16s), two independent TLS labs accepted, dashboard queue Playwright 1 passed/1 deselected (2.01s), two operator requests completed via real dispatcher (clean b1adc705-6de3-405b-9309-cb539295fbb4, defective 580c8194-d4fc-4405-b785-71ba911c0da5); four reservations and four verified pinned TLS GETs each, counters 32 accepted/3 denied each, reports digests 1271bc114922e9761998c03d83fda6a24d57712b0cbd875b59d12f08d0920912 and 5895784c0d047fd34cd17ec3dfecc29b471984f1a557cc928c8c37eb86f22558. Pre-provision retained marker blocked redispatch; explicit recovery revoked unclaimed request. Final results test API assertions and displayed completed history passed up to line 163; test_results_from_dashboard failed (1 failed/1 deselected, 1.43s) with Playwright strict mode violation while switching selected report, matching both old 404 and new 200 catalog rows. Existing React detail is keyed by session and validates returned identity; generic locator/count checks do not synchronize on the actual selected report. Log does not establish a persistent duplicate DOM or data corruption. Added loaded session/digest attributes to real detail and identity-bound assertions, global uniqueness checks, four repeated alternating selections and exact four status-cell checks. No change to report retrieval, persisted results, security, dispatch or schema. Outer disposable Compose removed; final independent per-request absence assertions not reached; prior operator path logged saved reports after its cleanup. No overall PASS or duration reported. No Docker or pwsh in assistant container (command -v returned no executable); correction pending native focused rerun.
