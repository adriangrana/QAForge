# M1 current closure review — 2026-12-05

**Status: local fixture acceptance reported passed; milestone/release remains open.**

Evidence: maintainer reported `M1 acceptance: 273 checks passed.` (artifacts qaforge-m1-test-c3e09d2f). Expected 96 pytest cases; individual output, exact checkout and restore verification JSON not supplied. Standalone fingerprint preflight separately confirmed on Windows PowerShell 5.1.26100.10068. The last detailed log for qaforge-m1-test-8f5b4e58 confirms 13-state/28-transition cyclic exploration (84/92 actions, 83/91 requests), one-second cooperative deadline without EPIPE, and a forced hard-deadline test with EPIPE that passed cleanup. This is I-level controlled fixture evidence, not independent R-level release acceptance or C-level authorized client evidence. Full historical audit retained in M1_ACCEPTANCE_AUDIT.md.

## Current requirements

| Requirement | Implemented fixture evidence | Remaining gap / decision |
| --- | --- | --- |
| FR-01 | Projects, immutable synthetic scope and budgets | No arbitrary authorized target configuration; M2. Single trusted operator, no tenancy. |
| FR-02 | UI queue, event/activity cursor polling, cancel, expiry recovery, mutex and exact container cleanup | Foreground Windows dispatcher; no pause, heartbeat or distributed fencing. Cancellation bounded by polling, not zero subsequent actions. |
| FR-03 | Five persisted states/eight transitions, same-URL modal, frontier; larger cycle acceptance 13/28 | Larger graph test-only, fixed route/state vocabulary, no generic SPA traversal. |
| FR-04 | Six deterministic form cases, fixed stateless POST, fresh contexts | No explicit variable seed, above-max test or reset endpoint; proposed fixture contract needs review. |
| FR-05 | Non-forwarding proxy, network-none worker, strict intent, observation minimization, canaries and bounded approved PNG | Fixed fixture policy, not general PII redaction; driver diagnostic exposure and hard-stop EPIPE residual. Broader external threats deferred, not passed. |
| FR-06 | Three seeded defects, clean controls, two matching reproductions, focused replay, evidence | No generic business assertions or occurrence tracking. |
| FR-07 | Executable typed Playwright export, JSON report API/local artifact | JSON download UI now implemented and focused acceptance reported passed; executive/PDF/HTML/Excel/JUnit reports remain pending. |

## Other gates

- Resource measurements, rate/connection limits and local copy retention covered in fixture acceptance. Not a hard aggregate disk bound or scalability proof.
- Application dependency locks and pinned images adopted. Native OS/browser binary snapshot and byte-identical build not established. Latest 273 summary alone does not establish a cold build.
- Logical backup/restore passed per owner report. No automated offsite backup or full persistent workspace recovery.
- Remaining engineering checks: explicit backend lint/types and versioned build identity; dependency/license/security review; independent release audit. No GitHub Actions use by agent (operator instruction). Do not mark missing gates passed.
- Original proposed validation contract also names a benign third-party failure control; current policy denies unexpected subresources instead. Explicitly record fixture-specific alternative before closure; do not infer that benign third-party failures are generally classified correctly.
- Original proposed limits differ from implemented fixed-fixture caps (60 actions, 10 states, 100 requests, 45s; proxy rate/burst 32 and 8 handlers); larger test uses isolated test-only caps. Approve local defaults explicitly; external target rates require separate policy.

## Decisions for maintainer

1. Approve or reject ADR-001-M1-LOCAL-ORCHESTRATION.md (PostgreSQL queue/foreground dispatcher/REST polling versus Redis/Celery/WebSockets).
2. Review real current UI, including unified Jobs, pipeline, findings, graph, project configuration and incomplete states. Automated acceptance is not visual/product approval.
3. Review fixture contract differences and remaining engineering checks. Do not waive original safety gates or claim general external-target readiness.

No tag, merge, release or transition to M2 has been authorized. No new runtime changes in this review. Stop at this checkpoint for explicit decisions; complete relevant pending acceptance work before release.

## M1 workspace navigation — seven operational destinations

Owner requested continuing the M1 product structure after reviewing the three-entry sidebar. Implemented grouped navigation: Workspace (Overview, Projects, Test runs), Exploration (State explorer, Findings), Management (Reports, Settings). State explorer and Findings are dedicated project-scoped report workspaces, sharing the existing graph/frontier and finding/form/evidence/replay/export components. Selection is preserved when moving between these report workspaces, reset on project switch, with explicit loading/empty states and a link back to the existing unified Jobs history. Reports displays recorded per-execution counts and downloads the exact authenticated JSON API response, including stored report digest and metadata; it is not an aggregate trends report, and PNG bytes are not embedded. Settings displays immutable project scope and saved budgets, opens the real next-run budget configuration, and disconnects the local operator session. Host backup/dispatcher maintenance stays outside the browser. No placeholder menu items, fake counters, new API endpoints, schema/dependencies or external-target permissions. Recent report window remains the existing 50. PDF/HTML/Excel/JUnit exports, cross-run findings and trend aggregation, regression suites and advanced settings remain later increments. CSS groups sidebar navigation with bounded desktop overflow and responsive wrapping. A late replay callback cannot change the active job in a different project.

Added real Chromium workspace_sections_acceptance.py (one test: seven destinations, actual persisted clean/defective form reports, graph and confirmed findings, selected report retention, exact downloaded JSON equality to API, responsive overflow, opening existing job, empty project, scope and next-run defaults, disconnect). Scoped prior graph-tab locator to Run details to avoid ambiguity with the new sidebar destination. Included new test in existing full forms dashboard step; no old checks removed; expected 273 script checks and one additional pytest case (previous expected 96, now 97). New focused Dashboard runner creates two real form-enabled jobs in a disposable project and runs the new test; expected five script checks and one pytest case, not full dashboard/dispatcher regression. No local Docker/PowerShell execution or frontend build by agent; source inspection only. Owner to run focused gate and review actual UI before closing M1; final full gate at milestone closure. No GitHub Actions, merge or release. Architectural ADR remains explicitly proposed pending formal closure approval.

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./scripts/Test-M1Focused.ps1 -Suite Dashboard
```

## Focused dashboard acceptance — owner report, 2026-12-05

Owner reported `M1 focused Dashboard: 5 checks passed in 41,96 seconds. NOT full acceptance.` Chromium workspace acceptance: 1 passed in 2.44s. Host fingerprint parser passed (PowerShell 5.1.26100.10068), disposable synthetic form scope verified, defective and clean jobs completed with evidence bundles verified and stored, and Compose containers, networks and test database volume were removed. Both images built using cached layers. Retained artifacts: `artifacts/qaforge-m1-focus-0aaf763d`; defective run `70479ead-6825-4a84-85f4-9da310b0717b`; clean run `034bf4b3-2d7d-44c2-ae49-8607934c6bee`. Exact tested SHA was not printed in the supplied log; git pull reported already up to date. This is owner-reported focused fixture evidence, not visual product approval, cold-build verification or full milestone acceptance. The focused Dashboard gate is satisfied on the reported checkout. Remaining closure decisions and gates above still apply.

## Product review and validation provenance increment

Owner identified duplicate run-level and independent exploration views. The current separate pages select persisted reports; they are not consolidated findings or an accumulated graph. Product approval remains open; planned M2 project/environment-aware aggregation is not implemented. New validation-evidence.json instrumentation captures Git SHA/dirty flags, lock/build hashes, suite/cold-build request, tool versions and image IDs on successful assertions (before teardown); pending execution. This improves versioned local acceptance evidence, not release/build certification. No new runtime permission, release or waiver of outstanding lint/type, dependency/license/security and fixture-contract decisions.


## Owner-directed continuation; separate M2 development

Owner asked to batch M1 and M2 work without repeated local testing until the next session. M1 validation provenance changes are on feature/m1-dispatcher-recovery (aa37f48). This M2 branch contains schema 10 environments and bounded project intelligence, addressing the previously duplicated exploration views. These are development changes, not M1 release approval or full M2 acceptance. Architecture ADR remains proposed, fixture-contract deviations, backend lint/types, dependency/license/security review, visual review and final full/independent acceptance remain open. No external targets, no merge/tag/release.


## M1 engineering follow-through on M2 branch — 2026-12-05

Ported the offline dependency inventory and its four passing synthetic unit controls from M1 (1effb54; documentation c8e34bf). Git blobs are identical to the locally tested files: 9da128f897c5d44c5de58ca2674fa1d368970ada and 3dd29cabedf6abfaa312fc5001d10e021a308f5a. The tool checks adopted lock digests, exact Python pins and hashes, npm manifests, registry origins and SRI; records declared npm licenses and unknown Python licenses. No runtime, schema or target-scope changes. Local Python unittest: four passed in 0.005s, on synthetic inputs only. Actual installed inventory, license and vulnerability review, native dependencies, lint/types, Windows/Docker and release gates remain pending. No new M2 runtime functionality or claim of M1/M2 acceptance in this increment.


Maintainer visual review: owner shared the running M1 Overview and seven-entry sidebar and stated it looked good. General direction and displayed layout accepted for continuation, not exhaustive product acceptance. M1 branch records this in 0076dc0. Remaining gates unchanged except this limited visual review. M2 offline target-scope and static UI probe evidence is not M1 release evidence.


## Maintainer full M1 rerun — 2026-12-05

After the M1 visual direction review and validation provenance instrumentation, maintainer was instructed to switch to feature/m1-dispatcher-recovery, pull, and execute Test-M1.ps1. Maintainer reported `M1 acceptance: 273 checks passed`. This is a new owner-reported full local fixture acceptance result, not a new independent release audit. The exact tested SHA, individual pytest output, validation-evidence.json, backup verification and teardown log were not supplied in this report. M1 branch HEAD observed at recording: 0076dc072266e2db13f9705d9aa7a614f915989e; not independently established as the tested checkout. General Overview/sidebar design review recorded previously. Remaining gates include formal ADR and fixture-contract decisions, backend lint/types, current installed dependency/license/advisory review and independent release acceptance. M2 disposable validation can proceed; no merge, tag, release, persistent schema upgrade or external target execution authorized by this result.
