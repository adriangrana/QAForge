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

The suite first performs native PowerShell syntax preflight, then runs its own lab servers on disposable internal networks with ephemeral TLS, fixed fixture logical address mapping, exact path approvals and independent firewall, then persists observed statuses in separate disposable QAForge scopes. Does not use the manually published local ports, does not contact example.com or public DNS, does not enable public target execution. Keeps reports in artifacts. A real independent application process is exercised, but the boundary remains controlled. Future authentication, writes, dynamic navigation, actual external provisioner and API JSON pilot are separate work. Native acceptance pending.


## Native pilot failure diagnostics

Owner native TargetLab run (2026-12-09; exact HEAD not printed, follows e82a27d instructions), artifact qaforge-m1-focus-fbd64f0c: PowerShell syntax 42 tracked files passed, fingerprint parser schema 9–20 passed, both application HTTP variants and write denial passed (3 pytest, 0.61s), manifest staging and read-only provisioning review passed. Then bounded Docker command failed exit 1; stdout/stderr and precise command were not shown. Outer Compose API/db/volume/networks removed, no complete focused acceptance or independent final split-resource absence record. Source inspection at e82a27d identifies an unconditional module-level NameError: target_split_topology.py constructs LAB_SCOPE using ProposedReadScope without importing it. This would cause the first baseline invocation to exit 1, consistent with the console, but original traceback not supplied; exact runtime cause remains to be verified by rerun. Added missing import, native fixture import/scope regression to the existing test_testlab.py smoke suite, and retained stdout/stderr for the fixed synthetic baseline probe in split-baseline.log before cleanup. No general stderr dumping, no new route/network permissions or port changes. No full matrix rerun needed yet; rerun TargetLab only. Native Windows/Docker execution not available to assistant.
