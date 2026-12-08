# Northstar — QAForge Test Lab

A separate fictional shop, no real users, database, external services or persistent volumes. The clean and defective versions differ only in fixed response behavior. Run manually on the Windows reference host in Git Bash:

```bash
docker compose -p qaforge-testlab -f compose.testlab.yaml up -d --build --wait
```

- Clean: http://localhost:3101/
- Defective: http://localhost:3102/
- Stop: `docker compose -p qaforge-testlab -f compose.testlab.yaml down`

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
