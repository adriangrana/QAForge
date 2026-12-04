# M1 — first vertical slice: persistent fixture results

Status: implemented, pending maintainer local validation. M0 functional reference gate passed (38 tests). No dashboard or release.

## Local acceptance (Windows PowerShell / Docker Desktop)

From repository root on `feature/m1-local-mvp`, with Docker Desktop running and a recent Docker Compose supporting `up --wait`:

```powershell
.\scripts\Test-M1.ps1
```

The script uses port 18080 on 127.0.0.1; it must be free. It generates random temporary credentials in the process environment, builds both images, runs the existing 38 M0 tests, and starts an isolated test Compose project with its own PostgreSQL volume. Browser containers are separate, non-root, sandboxed and run with --network none. Each executes the actual M0 supervisor in clean or defective mode. The script copies the resulting real reports and PNGs into gitignored artifacts/, imports the reports via the trusted operator CLI and queries the real API. It verifies authenticated and unauthenticated responses, graph and findings, exported PNG hashes, import idempotency/conflict handling, invalid report rejection and persistence after both service containers are recreated without deleting the database volume. The disposable test project and its volume are removed in finally; local exported artifacts remain.

No tests have yet been executed for this M1 increment. The script needs local Docker and PowerShell; neither is available to the agent. Direct package versions are pinned; transitive versions and image digests are not locked. Installation requires network access to package/image registries during build, not browser execution.

## API (all data routes require Bearer token)

- GET /healthz: database health only, no run data.
- GET /api/v1/runs?limit=50: newest imported runs (maximum 100).
- GET /api/v1/runs/{uuid}: full persisted synthetic report.
- GET /api/v1/runs/{uuid}/graph: states and transitions.
- GET /api/v1/runs/{uuid}/findings: persisted findings.

PostgreSQL JSONB is the first durable source of truth; migration 001 is applied transactionally on API startup. The CLI accepts only a bounded, completed sandbox-requested M0 fixture envelope from trusted local operator stdin. A UUID identifies a run; same UUID/same report is idempotent, same UUID/different content is rejected. This is not a public upload feature or arbitrary report sanitizer. No API route accepts paths or external URLs, starts browsers, or serves files. Evidence metadata is in PostgreSQL, actual PNGs remain in the local export folder. The database is not published to the host and the API is mapped only to loopback. Development credentials and owner role are not production authentication/RBAC.

## Next increment

After local acceptance: durable project/run state transitions, explicit queued/running/cancel states and isolated worker dispatch. Later add Redis/Celery, event replay, authenticated artifact storage, React UI and deterministic form generation. Preserve the M0 network isolation; do not attach browsers to the control-plane/database network.
