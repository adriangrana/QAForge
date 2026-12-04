# M0 — offline browser prototype

Status: **partial M0; fixture integration evidence (I), not release acceptance**.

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
