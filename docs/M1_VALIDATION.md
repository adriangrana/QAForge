# M1 — first vertical slice: persistent fixture results

Status: initial persistence/API and lifecycle slices validated by maintainer; dashboard increment pending local acceptance. M0 functional reference gate passed (38 tests). No dashboard or release.

## Local acceptance (Windows PowerShell / Docker Desktop)

From repository root on `feature/m1-local-mvp`, with Docker Desktop running and a recent Docker Compose supporting `up --wait`:

```powershell
.\scripts\Test-M1.ps1
```

The script uses port 18080 on 127.0.0.1; it must be free. It generates random temporary credentials in the process environment, builds both images, runs the existing 38 M0 tests, and starts an isolated test Compose project with its own PostgreSQL volume. Browser containers are separate, non-root, sandboxed and run with --network none. Each executes the actual M0 supervisor in clean or defective mode. The script copies the resulting real reports and PNGs into gitignored artifacts/, imports the reports via the trusted operator CLI and queries the real API. It verifies authenticated and unauthenticated responses, graph and findings, exported PNG hashes, import idempotency/conflict handling, invalid report rejection and persistence after both service containers are recreated without deleting the database volume. The disposable test project and its volume are removed in finally; local exported artifacts remain.

First slice local result: 38 M0 tests and 26 M1 checks passed; image builds and PostgreSQL/API recreation succeeded. The extended lifecycle tests described below have not yet been executed. The script needs local Docker and PowerShell; neither is available to the agent. Direct package versions are pinned; transitive versions and image digests are not locked. Installation requires network access to package/image registries during build, not browser execution.

## API (all data routes require Bearer token)

- GET /healthz: database health only, no run data.
- GET /api/v1/runs?limit=50: newest imported runs (maximum 100).
- GET /api/v1/runs/{uuid}: full persisted synthetic report.
- GET /api/v1/runs/{uuid}/graph: states and transitions.
- GET /api/v1/runs/{uuid}/findings: persisted findings.

PostgreSQL JSONB is the first durable source of truth; migration 001 is applied transactionally on API startup. The CLI accepts only a bounded, completed sandbox-requested M0 fixture envelope from trusted local operator stdin. A UUID identifies a run; same UUID/same report is idempotent, same UUID/different content is rejected. This is not a public upload feature or arbitrary report sanitizer. No API route accepts paths or external URLs, starts browsers, or serves files. Evidence metadata is in PostgreSQL, actual PNGs remain in the local export folder. The database is not published to the host and the API is mapped only to loopback. Development credentials and owner role are not production authentication/RBAC.

## Next increment

After local acceptance: durable project/run state transitions, explicit queued/running/cancel states and isolated worker dispatch. Later add Redis/Celery, event replay, authenticated artifact storage, React UI and deterministic form generation. Preserve the M0 network isolation; do not attach browsers to the control-plane/database network.


## Second increment — durable jobs and isolated dispatcher

Migration 002 introduces PostgreSQL-backed fixture jobs and monotonic status events. The authenticated API accepts POST /api/v1/jobs with an Idempotency-Key UUID header and JSON mode (clean or defective); GET /api/v1/jobs, GET /api/v1/jobs/{id}, POST /api/v1/jobs/{id}/cancel, and GET /api/v1/jobs/{id}/events?after=0 expose lifecycle and replay. No arbitrary URLs or commands are accepted. Existing /runs endpoints return persisted successful results; a completed job and its report share the same UUID.

A trusted local operator invokes scripts/Invoke-M1Worker.ps1 with the active Compose project and artifact root, using the existing API environment variables. The dispatcher claims one job through an internal CLI, runs the unchanged M0 supervisor in a separate network-none container, polls cancellation, copies results locally and removes its container before acknowledging terminal state. API and browser containers have no Docker socket. Result persistence and completion event are atomic. A fixed 120-second lease bounds claims; expired leases fail the job and block further claims until explicit trusted cleanup acknowledgement. No heartbeat or automatic retry yet. Manual recovery requires verifying removal of the named qaforge-job-UUID container before running the recover CLI. This is a local operator trust boundary, not a production scheduler.

Run the same Test-M1.ps1 script from repository root (Git Bash: powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1). It reruns all earlier tests and extends the gate with real queued dispatch, idempotency, exclusive claim, cancellation transitions, lease-expiry controls, event sequence and persistence across container recreation. Claimed-job cancellation and lease expiry controls are synthetic database lifecycle tests without launching a browser; M0 still exercises real browser cancellation. New results pending. Redis/Celery, continuous worker service, WebSockets, authenticated PNG serving, project model and UI remain future increments.


## Third increment — first real dashboard

The maintainer reported 54/54 checks passed for the second increment. This validates the queued fixture dispatcher, durable state transitions and recovery controls on the reference local setup.

Run from Git Bash:

```bash
git pull
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1.ps1
```

The previous gate remains intact; an additional explicit Playwright UI acceptance suite runs against the actual API on the disposable project's internal network. It is not the autonomous browser worker, which remains network-none. Expected: 55 script checks including one UI gate; the new tests and frontend build are pending local execution. No GitHub Actions. Direct npm versions are pinned; transitive npm lockfile and dependency audit pending.

After acceptance, launch a persistent local review workspace:

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Start-M1.ps1
```

Open http://127.0.0.1:18080/ and use the token printed in the terminal. Keep the terminal open; the foreground host dispatcher polls the durable queue and starts the isolated browser for fixed fixture jobs. Stop with Ctrl+C; the local database volume is retained. The test script and local launcher use the same port: stop one before running the other. The launcher saves generated development credentials in gitignored artifacts/m1-local/local-config.json (plaintext local configuration; do not share or commit; keep it with the matching database volume). Run only one launcher for this local project. No credential persistence in browser storage; reconnect after refresh.

The UI currently polls REST, with event cursor replay, not WebSocket streaming. Evidence files remain local; the UI exposes their metadata only. Real form testing, project management, regression export and production-grade job transport are not implemented. If dispatcher interruption leaves an unresolved lease, use the previously documented manual recovery after verifying container removal.
