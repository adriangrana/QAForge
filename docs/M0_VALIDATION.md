# M0 — offline browser prototype

Status: **M0 functional acceptance passed in maintainer Docker; fixture integration evidence (I), awaiting user review, not release acceptance.** Historical checkpoints below retain their original results.

This increment implements a bounded breadth-first traversal of a controlled HTML fixture. Playwright loads each known fixture document in a fresh Chromium context with `page.set_content`, observes real DOM links, fingerprints states, captures real uncaught JavaScript errors, and reproduces the error twice before confirmation. The virtual URLs are graph labels, not real HTTP destinations. The fixed allowlist prevents external target input. All browser requests are denied, contexts are offline, service workers are blocked, and WebSockets are closed. Chromium receives an unusable local proxy configuration as defense in depth; this does not establish worker-level egress isolation. No arbitrary URL or credentials are accepted.

## Run locally

From the repository root, in Bash/Git Bash (after activating a Python virtual environment):

```bash
python -m pip install -r backend/requirements.txt
python -m playwright install chromium
PYTHONPATH=backend python -m qaforge.demo --output artifacts/defective.json
PYTHONPATH=backend python -m qaforge.demo --clean --output artifacts/clean.json
python -m pytest -q
```

In PowerShell set `$env:PYTHONPATH = "backend"` first, then run `python -m qaforge.demo` with the same arguments. The browser sandbox is requested by default. `--chromium-executable` selects an installed Chromium binary. The `--allow-unsandboxed-fixture` flag exists solely for the fixed, trusted offline fixture in an already isolated development environment; do not use for arbitrary sites. Tests honor `QAFORGE_CHROMIUM` and `QAFORGE_UNSANDBOXED_FIXTURE`. No external AI keys or calls are required.

The CLI writes JSON and, if a second replay captures a failure, a PNG. Its exit status is 0 for a completed run (including runs with findings) and 2 for incomplete, failed or cancelled runs. A finding count is not an exit code. Supported limits: actions, states, requests, elapsed time; a cancellation flag can be supplied with `--cancel-file`. Checks occur between actions and after DOM capture; immediate mid-action cancellation and hard wall-clock termination are not yet established. Screenshot evidence contains only fixed synthetic fixture content.

## Observed validation

Reference environment: Python 3.13.5, Playwright 1.57.0, pytest 9.0.2, system Chromium 144.0.7559.96, Linux container. Browser policy blocked `page.goto` for virtual and loopback URLs (ERR_BLOCKED_BY_ADMINISTRATOR). OS network namespace creation was unavailable. The prototype was therefore validated using `page.set_content`, not real HTTP navigation. Chromium sandbox was explicitly disabled for this trusted offline fixture in the test container only. These constraints are not satisfied production security gates.

Commands executed:

```bash
PYTHONPATH=backend python -m qaforge.demo --chromium-executable /usr/bin/chromium --allow-unsandboxed-fixture --output /tmp/qaforge-defect.json
QAFORGE_CHROMIUM=/usr/bin/chromium QAFORGE_UNSANDBOXED_FIXTURE=1 python -m pytest -q
```

Observed defective run: completed, 3 states, 5 transitions, 5 actions (including 2 clean-context replays), 1 confirmed uncaught JavaScript error, 1 denied out-of-scope link, 0 intercepted network requests, screenshot saved. Clean run assertions: 3 states, 5 transitions, 3 actions, 0 findings. Tests cover exact scope, fingerprinting, invalid limits, defective and clean fixture, action budget, state budget, pre-start cancellation and incomplete reproduction. Nine tests passed. No actual request crossed the network; zero intercepted requests is not proof that the independent network guard or OS-level egress is fully tested.

## Remaining M0 acceptance work

- Build a controlled local HTTP demo and real browser navigation/replay of paths; test HTTP status and JavaScript oracles against clean controls.
- Implement independently enforced worker-level egress, test scope trap and request-denial behavior; keep arbitrary external targets disabled.
- Persist actual actions and edge outcomes (current transitions are discovered links between observed fixture documents, not verified clicks). Replay from clean state with actual paths, not direct fixture loading.
- Add hard timeout/cancellation verification, worker cleanup and request budget tests; add CI and a complete dependency lockfile. Current requirements pin direct dependencies only.
- Update PROGRESS.md with evidence and run all M0 gates before M1. No dashboard, durable database, form generator or CI integration is included in this increment.

Do not label M0 complete or expose arbitrary targets based on these results.

## HTTP transport increment — second checkpoint

Added `backend/qaforge/http_fixture.py` (fixed local HTTP responder, no upstream forwarding), `backend/qaforge/http_demo.py` (BFS with actual browser link clicks and path replay from the root), `backend/tests/test_http_fixture.py` and `backend/tests/http_browser_acceptance.py`. The latter is an explicit acceptance suite, not part of default discovery. Existing offline prototype remains usable. The synthetic origin is fixed and cannot be supplied by a user; the transport only serves exact GET requests to four fixture routes, rejects unknown hosts, methods, CONNECT and query variants, and applies a bounded request budget. Browser request routing is a separate check. This transport is not an OS-level egress sandbox and does not permit arbitrary targets.

New seeded defects: an HTTP 404 and the existing uncaught JavaScript exception. Clean mode removes both. The intended browser acceptance is four states, seven verified link transitions, two confirmed defects with two clean-context replays each, and zero findings in clean mode. Those outcomes are **targets, not observed results**.

Observed local results (same managed Chromium environment as above):

- `QAFORGE_CHROMIUM=/usr/bin/chromium QAFORGE_UNSANDBOXED_FIXTURE=1 python -m pytest -q`: **20 passed in 8.22s**, including the previous nine and eleven new transport/contract tests using real loopback HTTP connections from Python.
- `PYTHONPATH=backend python -m qaforge.http_demo --chromium-executable /usr/bin/chromium --allow-unsandboxed-fixture --output artifacts/http-demo.json`: failed at initial `page.goto`, `net::ERR_BLOCKED_BY_ADMINISTRATOR`, zero observed browser states and findings; transport accepted zero and denied seven background requests. No browser policy was changed or bypassed.
- `QAFORGE_CHROMIUM=/usr/bin/chromium QAFORGE_UNSANDBOXED_FIXTURE=1 python -m pytest -q backend/tests/http_browser_acceptance.py`: **2 failed in 2.28s**, both at the initial browser navigation with that policy error. Not counted as passing, and no assertion was weakened.

Run on an authorized local development machine (Git Bash, virtual environment and dependencies installed as above):

```bash
PYTHONPATH=backend python -m qaforge.http_demo --output artifacts/http-defective.json
PYTHONPATH=backend python -m qaforge.http_demo --clean --output artifacts/http-clean.json
python -m pytest -q
python -m pytest -q backend/tests/http_browser_acceptance.py
```

Keep the browser sandbox enabled by default. Remaining gates: browser click/path replay and oracle validation in a permitted environment, HTTP screenshot evidence, independent worker-level egress, cancellation/deadline hard enforcement, broader request-denial tests, lockfile and CI. The HTTP transport budgets accepted/denied requests and rejects later requests (429); it does not stop a process from attempting additional connections. No general web crawling or M1 approval yet.

## Supervisor and CI increment — third checkpoint

Added a POSIX process-group supervisor (`backend/qaforge/supervisor.py`) for the fixed HTTP demo. A monotonic deadline includes worker startup, cancellation uses a flag file or KeyboardInterrupt, and termination escalates from SIGTERM to SIGKILL after a bounded grace period. A fresh worker report is collected from a temporary directory, then the supervisor envelope is written by atomic replacement. An incomplete report is not promoted to success. The supervised CLI keeps the browser sandbox enabled; no arbitrary target or command can be supplied through it.

This is not a full process-tree or cgroup guarantee. Descendants that leave the process group, host scheduling delays, failure of the supervisor itself, and native Windows process management remain outside this evidence. Tests exercise controlled Python children, not complete browser cleanup. The report file is atomically replaced, not a fully durable event store.

### Observed local results

- Initial regression: 26 passed, 1 failed. The forced-termination test used a deadline too short to reliably install the child's SIGTERM handler. Corrected the test to require an explicit readiness marker and exercise SIGKILL with sufficient startup budget. The descendant test also requires evidence that the child actually initialized.
- `python -m pytest -q backend/tests/test_supervisor.py`: **7 passed in 7.76s**.
- `QAFORGE_CHROMIUM=/usr/bin/chromium QAFORGE_UNSANDBOXED_FIXTURE=1 python -m pytest -q`: **27 passed in 17.41s** (same fixed offline fixture exception documented above). Includes process exit, failed launch, forced termination, running cancellation, same-group descendant cleanup, pre-start cancellation with stale report replacement, invalid deadlines.
- Browser HTTP acceptance remains unverified in this environment. Previous two failures due to the managed browser policy are not erased by the default regression result.
- `backend/requirements-linux-py313.lock` pins the direct and transitive package versions from the observed Linux/Python 3.13 environment. It is a version snapshot, not an artifact hash lock or a verified Windows lock.

### Local usage (Linux / WSL)

```bash
python -m pip install -r backend/requirements-linux-py313.lock
python -m playwright install chromium
PYTHONPATH=backend python -m qaforge.supervisor --seconds 45 --cancel-file artifacts/stop.flag --output artifacts/supervised.json
```

Create `artifacts/stop.flag` from another terminal to request cancellation; remove it before the next run. On native Windows the existing direct HTTP CLI remains available, but hard process supervision is not implemented.

### CI and independent containment configuration

`.github/workflows/m0-validation.yml` configures two independent jobs: a normal Linux/Chromium run with explicit HTTP acceptance, and a containerized run using `infra/Dockerfile.m0`. The latter runs as an unprivileged user with `--network none`, no added capabilities, no-new-privileges, PID and memory bounds. Both include the explicit browser gate; failures are not suppressed. Dependencies and browser assets are installed at build time, before runtime network isolation. The image does not mount host files or credentials. The Chromium sandbox is requested; if the runner/container cannot support it, the job must fail and the environment limitation be investigated rather than disabling safeguards for arbitrary targets.

The workflow YAML parsed locally, and all six new file blob hashes match the local files. Docker is unavailable in the local execution environment, so neither the image build nor network containment has been validated locally. GitHub accepted the workflow at commit `7799e3846f21dc05473548ae604771c6a6ca8b80`; the first push run (ID 47300711690) was reported **in_progress** when checked. No CI success or independent egress acceptance is claimed. The workflow currently uses version tags for GitHub Actions and a Python base-image tag; digest/hash pinning is a later reproducibility hardening task.

M0 is still partial. Remaining: observe CI results, resolve real navigation or sandbox failures, validate complete browser cleanup and container egress, add HTTP evidence, and run all M0 acceptance gates before M1. No arbitrary target support or release.

## Maintainer Docker acceptance — 2026-12-04

The maintainer reported two successful local Docker runs using the `qaforge-m0` image and the documented `--network none`, dropped capabilities, no-new-privileges, PID and memory bounds. Default regression: **27 passed in 10.90s**. Explicit `python -m pytest -v backend/tests/http_browser_acceptance.py`: **2 passed, 1 warning in 3.73s** (both defective and clean fixture cases passed). Environment shown by pytest: Linux, Python 3.13.18, pytest 9.0.2, pluggy 1.6.0. The warning was inability to write `/app/.pytest_cache` as the non-root user; it is harmless and can be avoided with `-p no:cacheprovider` without changing permissions.

This is maintainer-reported fixture integration evidence, not independently captured logs or a CI result. The image digest and exact checkout were not supplied. The assertions in the published acceptance suite cover four states, seven verified-click transitions, two reproducible seeded defects and zero clean-control findings. The earlier managed-browser failure is no longer a blocker for the maintainer's Docker environment. No claim is made about arbitrary sites, active network escape probes, hard browser-process cleanup or full M0 release acceptance. Remaining work: durable HTTP evidence, explicit isolation/cleanup checks, and CI confirmation.


## HTTP evidence increment — pending local validation

The maintainer validated the previous Docker image with 27 regression tests in 11.56s and 2 HTTP acceptance tests in 3.55s; no warning appeared in the supplied output. Future M0 feature checks use the maintainer's local Docker, not automatic GitHub Actions.

The HTTP CLI now records replay path, HTTP status, state fingerprint and full-state matching for both clean-context replays. Only matching confirmed findings can reference PNG evidence from the second replay. Each artifact has a relative filename, size and SHA-256; screenshots contain fixed synthetic fixture content only. A capture failure is reported as an omission, not a fabricated image. A fresh subdirectory is used per run, so older screenshots cannot be accidentally referenced by a new run. Supervised execution places evidence next to the final report rather than inside the temporary worker directory. Interrupted runs may leave unreferenced artifacts; automatic artifact cleanup is not implemented.

Run the existing Docker build and network-none default command. Expected 27 default + 4 explicit HTTP acceptance tests, including the incomplete replay and supervised evidence tests. These new tests have not yet been executed. No new isolation or complete browser-process cleanup claim is made.


## Isolated acceptance increment — pending local validation

Previous checkpoint: maintainer reported 28 regression tests passed in 11.73s and 4 HTTP acceptance tests passed in 6.39s. The worker import fix and supervised evidence persistence are now validated against the local fixture.

The Docker default command now runs 28 regression, 4 HTTP and 6 isolated acceptance tests. The last suite requires a dedicated Linux PID/network namespace, non-root execution, dropped capabilities, no-new-privileges and the requested Chromium sandbox. It explicitly checks the interface list and a reserved-address route failure, two independent browser/transport scope barriers against a reachable loopback listener, and live Chromium/driver cleanup after normal completion, cancellation, controlled failure and hard deadline. No third-party destinations are contacted. Live process scanning is a fixture-level observation, not a general guarantee for detached/malicious descendants or external targets. Exited zombies are excluded from the live-process metric and expected to be reaped by Docker init. The new suite is pending execution; do not claim isolation acceptance until it passes.


## M0 functional acceptance record — 2026-12-04

Maintainer-reported command sequence (PowerShell, repository root, feature/m0-autonomous-engine):

```powershell
git pull
docker build -f infra/Dockerfile.m0 -t qaforge-m0 .
docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m qaforge-m0
```

| Suite | Reported result | Duration |
| --- | --- | --- |
| Default regression | 28 passed | 11.59s |
| Explicit HTTP acceptance | 4 passed | 6.61s |
| Explicit isolated acceptance | 6 passed | 9.88s |
| Total | 38 passed | 28.08s (sum of suite times) |

Branch head at receipt: `4f073009b32b0c0cfb73f6ffa1347aead32ce081`. Tested checkout and image digest were not independently provided. No new GitHub Actions run requested or independent Docker execution by the agent.

| Functional M0 gate | Evidence |
| --- | --- |
| Autonomous bounded run and graph | Four observed states, seven verified click transitions in both HTTP fixture modes |
| Defect oracle and reproduction | Seeded HTTP 404 and uncaught JavaScript error; two matching clean-context replays per finding |
| Negative control | Zero findings in clean mode; incomplete replay remains suspected |
| Evidence | JSON paths, statuses, replay details and PNG size/SHA-256; supervised persistence |
| Scope and isolation | Independent browser and non-forwarding proxy denial of reachable loopback trap; zero trap hits after positive control; loopback-only container, non-root, zero effective capabilities and no-new-privileges |
| Lifecycle | Actual live Chromium observations and cleanup checks after normal completion, cancellation, controlled failure and hard deadline |
| LLM independence | Fixed fixture tests execute in network-none container without external AI calls |

Functional gate passed for the controlled reference fixture. Limitations: no arbitrary target testing, no general security proof, no full process-tree/cgroup guarantee outside the dedicated container, no performance distribution, no full MVP acceptance. Formatting/lint/static typing, packaging metadata, hash/digest locks and CI success remain unverified or outstanding; CI is not used for feature-branch validation at maintainer request. Orphan artifact retention remains open. Stop for user review before M1.
