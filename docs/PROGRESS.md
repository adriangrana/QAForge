# Development progress

## Current baseline — 2026-12-04

Status: **M0 in progress — fixture integration evidence (I)**. A bounded offline Chromium prototype is implemented; full M0 acceptance remains pending.

Existing repository baseline: initial commit `c29ac720d1b996bafc6b45fbf69b5e270865bca7`, README and MIT license. Preserve the license.

### Completed in planning

- Product scope and non-goals defined.
- Modular LLM-free architecture and Mermaid system/lifecycle diagrams documented.
- Safety model, trust boundaries, oracle and validation contracts defined.
- Milestones M0–M4 and measurable acceptance gates defined.

### Milestones

| Milestone | Status | Evidence |
| --- | --- | --- |
| M0 CLI autonomous demo | Partial — maintainer Docker browser acceptance passed | I |
| M1 local MVP dashboard | Not started | D |
| M2 staging / regression | Not started | D |
| M3 continuous testing / integrations | Not started | D |
| M4 production readiness | Not started | D |

### Next action

Read AGENTS.md and [M0 validation](M0_VALIDATION.md). Maintainer Docker browser acceptance passed. Complete remaining gates: HTTP evidence, explicit egress probes, complete browser-process cleanup and CI confirmation. Do not start M1 or test external targets before relevant gates pass.

### Open design decisions / limits

- Select verified dependency versions, lockfile tooling and reference environment during M0.
- Confirm enforced worker egress mechanism on supported local operating systems; external-target runs remain disabled until M2 safety gates pass.
- Demo defect fixture, browser performance and cancellation thresholds remain unmeasured.
- No arbitrary business rules can be inferred from DOM; explicit oracles/contract configuration are required for such claims.
- The initial technology choices are proposed, subject to evidence-backed ADRs.

## M0 checkpoint — offline fixture

- Source: `backend/qaforge/demo.py`; tests: `backend/tests/test_demo.py`.
- Prior local validation: 9 tests passed, 3 states, 5 discovered link transitions, 1 confirmed seeded JavaScript error (2/2 replays), clean control with zero findings.
- Evidence: [M0_VALIDATION.md](M0_VALIDATION.md) records commands, environment and limitations. The browser could not navigate real HTTP in the validation environment; fixture documents were loaded directly. No worker-level egress or live navigation acceptance claimed.
- Publication: prototype published to `feature/m0-autonomous-engine` with maintainer authorization; `main` and `develop` remain at documentation baseline. No release or merge.


## M0 checkpoint — HTTP transport

- Implemented fixed local non-forwarding HTTP transport and real browser link-click/path-replay code; no arbitrary URLs accepted.
- Verified eleven new transport tests (HTTP 200/404, synthetic JS defect, exact scope, method/host/tunnel denial, request budget). Default suite: 20/20 passed.
- Explicit browser acceptance: 0/2 passed; both failed at initial navigation due to managed Chromium policy (ERR_BLOCKED_BY_ADMINISTRATOR). No real browser graph or HTTP defect confirmation claimed.
- Four source/test files published and blob hashes matched against the locally tested files. Details and rerun commands in M0_VALIDATION.md.
- Next: execute the browser acceptance suite in an authorized environment, diagnose any genuine implementation failures, add HTTP evidence and independent egress/hard cancellation tests, lock dependencies and CI. M0 remains partial; do not start M1 yet.


## M0 checkpoint — process supervision and CI

- Implemented Linux/POSIX deadline/cancellation supervisor, same-group process termination and atomic report envelope. Native Windows and detached descendants remain unsupported.
- Seven new supervisor tests passed; full default regression 27/27 in 17.41s. Initial timing-sensitive test was corrected with readiness evidence, not by weakening the signal assertion.
- Pinned Linux Python 3.13 dependency version snapshot; added two GitHub Actions jobs (normal browser and non-root network-none container). Six new file hashes verified. Docker unavailable locally. First workflow run 47300711690 was in progress at inspection; no CI success claimed.
- Next: inspect both CI job results, address actual failures, validate HTTP evidence and independent network containment and browser cleanup. M0 remains incomplete; no M1 or external targets. See M0_VALIDATION.md.


## M0 checkpoint — maintainer Docker acceptance

- Maintainer reported 27/27 regression tests (10.90s) and 2/2 real-browser acceptance tests (3.73s) in Docker Linux/Python 3.13.18 with the documented network-none invocation. Both fixture modes passed; one harmless pytest cache permission warning.
- Evidence is maintainer-reported, not independently captured; image digest and exact checkout not provided. See M0_VALIDATION.md.
- Next: persist HTTP screenshot/replay evidence, explicitly verify network containment and complete browser-process cleanup, inspect CI, then review M0 acceptance. No arbitrary target support or M1 approval yet.

## Handoff template (append at each functional checkpoint)

- Date, local commit, milestone and status:
- User workflow delivered:
- Files/modules changed:
- Exact test commands and observed results (including skips/failures):
- Evidence level (D/U/I/C/R), environment, fixture/build and seed:
- Security controls tested and residual risks:
- Remaining work / blockers:
- Next smallest executable step:
- Working tree and push status:

Keep this document concise. Do not count unexecuted tests as passed or use documentation as implementation evidence.
