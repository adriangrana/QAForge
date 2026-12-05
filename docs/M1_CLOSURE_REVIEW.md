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
| FR-07 | Executable typed Playwright export, JSON report API/local artifact | No dedicated JSON download UI or executive/PDF/HTML/Excel/JUnit report system yet. |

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
