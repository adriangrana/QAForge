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
