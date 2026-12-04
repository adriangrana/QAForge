# M1 acceptance audit — 2026-12-04

## Decision

**M1 remains open. No v0.1 release, tag, merge, or external-target execution.**

The maintainer reported `M1 acceptance: 202 checks passed.` for the form-evidence gate. The expected gate includes 55 pytest cases; individual results, timings and exact local checkout were not supplied. The last detailed log remains 179 checks / 54 pytest cases at `95ad46e`. Evidence level I (controlled fixture), not independent release acceptance.

Static review snapshot: `0dbc44f71819f2a6e9b1eaf524f00c6af75b8658`. Reviewed normative documents, worker/fixture, API, job and evidence persistence, acceptance scripts, Compose/Dockerfiles and dashboard styling. No runtime execution by agent or GitHub Actions inspection/execution.

**The maintainer explicitly rejects the current dashboard's visual/product quality.** It is a functional engineering interface, not an acceptable release UI. Technical acceptance alone cannot remove this release blocker. A redesigned, working interface must be reviewed and explicitly approved by the maintainer, separately from automated test results.

## Requirements traceability

| Requirement | Assessment | Remaining gap |
|---|---|---|
| FR-01 | Fixture integration passed | Fixed demo scopes and project budgets, not arbitrary targets or multi-tenant isolation. |
| FR-02 | Partial | Real API-to-dispatcher cancellation while Chromium is active; measured termination. |
| FR-03 | Partial | Same-URL semantic transitions and persisted unexplored frontier; current HTTP graph is URL-deduplicated and validated against four routes/seven edges. |
| FR-04 | Fixture integration passed | Six contract cases and exact synthetic POST authorization; explicit seed and above-maximum case absent; stateless reset rather than reset endpoint. |
| FR-05 | Partial, release blocker | Isolation and PNG integrity verified; redaction canaries, safe observation normalization and strict report schema not established. |
| FR-06 | Fixture integration passed | Three seeded defects, clean controls, two matching fresh-context reproductions, evidence and focused replay. No generic business-rule claims. |
| FR-07 | Fixture integration passed | Three executable TypeScript exports and JSON report API/local artifact; explicit JSON download and unsupported-export UX still desirable. |

Later FR-08–FR-14 remain outside M1. No actual client/staging evidence.

## Remaining original gates

- **Redaction:** raw page errors, headings, links and exception strings may be persisted. Add positive-control synthetic credential canaries and verify absence across persisted/exported JSON, API diagnostics, logs, TypeScript and screenshots. Omit unsafe artifacts; PNG hashes alone do not prove privacy.
- **Lifecycle:** real Chromium cleanup is covered in isolated M0 tests, but M1 running cancellation is a synthetic claim transaction. Exercise a genuine API-dispatched browser job, verify browser/container termination within five seconds from cancellation, no success report and queue continuation. Test real dispatcher loss during a stateless form job. Investigate the previously observed EPIPE on deliberate one-second deadline without suppressing errors or weakening limits.
- **Discovery:** implement approved same-route modal/state changes and typed semantic identity; preserve older reports and replay behavior. Persist frontier/partial outcome; add benign third-party failure control and missing form boundary/seed controls.
- **Scope and resource limits:** fixed non-forwarding proxy and network-none isolation are validated, including reachable loopback trap denial and explicit form POST controls. Complete applicable local threat matrix (redirect, subframe/popup/asset, unexpected action, flood, malicious DOM and paths), sustained request-rate gate, bounded retention, disk/memory measurement and larger cyclic fixture. External DNS/IPv6/metadata/rebinding and identity controls remain M2 prerequisites, not passed M1 claims.
- **Engineering:** complete dependency lock/hash and base-image digest reproducibility, frontend lockfiles/npm ci, backend lint/types, versioned build identity, backup/restore and retention. Current reference environment is Windows with Docker Linux containers.
- **Architecture decision:** existing PostgreSQL exclusive queue, foreground dispatcher and REST cursor polling are working. Original roadmap names Redis/Celery and WebSockets; document a proposed ADR to retain smaller local architecture, obtain explicit maintainer approval or implement the named components. No silent change to acceptance requirements.

## Product UI/UX release gate

The current dashboard aggregates project creation, scope, execution limits, history, telemetry, graph and findings into stacked panels with limited visual hierarchy. The existing stylesheet is a compact dark engineering prototype. Adding more panels or changing colors is not sufficient. The redesign must be implemented in React against the real API, preserving verified workflows; no mock metrics or fabricated activity.

Proposed information architecture for review:
- Persistent app shell with navigation and selected project context. Separate Projects, Runs, Findings and Settings views; Overview may summarize only data actually available.
- Dedicated run creation flow with scope/permissions and limits, rather than exposing every setting on the main screen. Explicit primary action, clear destructive/cancel confirmations where appropriate.
- Run workspace with concise status, elapsed time, actual budget usage where measurable, graph and activity, tabbed/sectioned investigation views and clear incomplete/blocked states.
- Findings list with type, classification, source run, observed/expected, evidence and replay/export actions; full detail rather than crowded table cells. Keep form and navigation evidence semantics accurate.
- Consistent typography, spacing, restrained color system, semantic status indicators, accessible contrast, keyboard focus, responsive desktop layout and usable smaller-screen behavior. Proper loading, empty, error, reconnect and historical-data states. Avoid arbitrary percentages, decorative fake charts and unsupported counters.

Acceptance: real browser walkthrough on the reference host covering project selection/creation, start, live activity, graph, all three findings, image preview/download, replay/export, budget exhaustion, cancellation and reload. Verify no horizontal page overflow at agreed desktop and small viewport sizes, accessible names/focus and keyboard navigation. Capture actual local screenshots for visual review (do not commit private artifacts). Automated E2E and functional regressions must pass, but **explicit maintainer visual approval is mandatory**. This document proposes structure, not an approved mockup or implemented design.

## Next steps

1. Redesign the dashboard as a product interface, independently of engine changes; preserve backend contracts. Establish a visual review checkpoint before marking UI complete.
2. Close technical blockers above in bounded slices, with positive/negative controls and actual local evidence.
3. Full integral acceptance: record exact checkout, commands, environment, counts, timings, residual risks and maintainer approval of the real UI. Only then consider v0.1. No M2, GitHub Actions or release while blocked.

## First redesign iteration (implemented; approval pending)

First product UI iteration: light neutral canvas, restrained blue accents, semantic status colors, persistent project context, sidebar navigation, Overview, Projects, Test runs and dedicated New run views. Run investigation separates Activity, Findings & tests, State explorer and Replay result. Job history supports search and status filtering. Form finding actions/evidence are outside the case table. Existing API, auth, budgets, replay/export, and persistence contracts unchanged. No mock data or added dependencies.

The maintainer requested an enterprise light visual direction inspired by Atlassian without copying it. The first implementation remains subject to local screenshots and functional validation. Independent cross-run findings/regression catalogues, deeper accessibility and product polish remain open. No release criteria waived.

## Second redesign iteration (execution workspace; approval pending)

Second product UI iteration — execution workspace. Maintainer accepted the general light color direction and organization in local screenshots, but requested replacing the flat Event timeline and Robot activity lists with interactive pipeline nodes. Run progress now displays actual persisted lifecycle records, an unrecorded outcome placeholder while nonterminal, selected record reason/timestamp and expandable technical records. Execution flow groups consecutive observed browser events at operation starts (navigation, replay attempt, form submission, terminal worker event), renders connected selectable cards and exposes exact chronological output, HTTP observations, action counters and receipt times. Follow latest tracks incoming batches; previous/next and first-signal navigation permit inspection without automatic selection changes. Raw activity stream remains available with a signal filter. Completed runs can open recorded findings/replay results from relevant nodes. No fabricated progress percentages, timings, evidence links or inferred causal graph. The selected node describes observed chronological records, not an exact real-time browser position; no backend changes or new dependencies.

The first iteration's general color palette and organization received positive feedback, not final product approval. Local UI acceptance and visual review of the new interactive pipeline remain required. Per-node exact timing, evidence linkage and causal graph require additional telemetry contracts; none are claimed. Technical blockers remain unchanged.

## Same-route discovery slice (implemented; acceptance pending)

Same-route semantic discovery slice: a fixed catalog dialog is now opened by a real, explicitly authorized button click. The worker verifies a unique approved DOM control and closed-to-open dialog state, retains the same URL with a distinct versioned semantic identity, and records a typed open_dialog edge. The browser guard blocks requests during the semantic operation; no new network permission or POST is introduced. One extra action and state count against the existing budgets. New full fixture runs expect five states and eight transitions (four URL states/seven navigation edges plus one dialog state/edge); prior reports remain readable/importable with their original four/seven graph. Focused replay paths do not execute dialog discovery. Full job commits require the new semantic version. The State explorer shows the extra node/edge and source document status; Execution flow shows Opening dialog / Dialog opened (same URL) without inventing a network response. Existing light design is retained.

The maintainer positively reviewed the actual pipeline screenshots, but complete local acceptance of the UI revisions has not been reported. FR-03 remains partial until the real gate is run and broader semantic discovery/frontier requirements are addressed. No release criteria waived. Professional reporting is a future product module, with executive/execution/defect/coverage/regression views and proposed additional export formats.

## Navigation frontier increment

Navigation frontier increment: record the active/pending authorized navigation paths and any pending approved catalog dialog action, with observed state and verified transition counts. Full runs include a completed navigation frontier in the persisted graph response. Migration 009 stores a bounded validated summary on budget-exhausted full jobs when the worker returns one, without creating a successful fixture_runs record. The summary is committed atomically with the terminal job status. If the supervisor terminates before a worker report is available, the frontier is unknown; no guessed pending tasks. Focused replay is excluded. Historical graphs remain readable. The UI shows the recorded frontier in State explorer and partial Activity results. This is navigation work only, not a resumable checkpoint, pending form cases, defect replay work or a coverage percentage.

Expected 213 script checks (205 + 8) and the existing 58 pytest cases, with expanded semantic and form-dashboard acceptance. Added checks cover empty completed frontiers, persisted partial summaries for action/state/request limits and survival after recreation; existing UI test inspects the actual max-states=1 job. Maintainer reported the previous semantic discovery suite passed; detailed counts and checkout not provided. New frontier gate not executed by agent. No dependencies, GitHub Actions, merge or external targets.

## Fixture observation minimization (acceptance pending)

Observation minimization increment: versioned fixture-observation-v1 accepts only the known headings, exact scoped links (including the fixed denial trap) and known static JavaScript oracle. Unknown links are omitted with a generic denial; unknown headings/errors fail closed without persisting raw values. Exception messages become fixed diagnostic categories. Actual PNG capture is permitted only for an independently specified static evidence document; unexpected markup causes explicit omission, not a fabricated/redacted image. Form response screenshots follow the same policy. Completed worker envelopes are validated against a bounded field vocabulary before job commit or trusted import; legacy report imports retain their digest but must satisfy the vocabulary. Existing persisted reports are not rewritten. API validation responses no longer echo submitted values. No new dependencies, network permissions or database migration.

Maintainer reported the prior 213-check frontier gate passed; detailed log/checkout not provided. Expected new gate: 215 script checks and 63 pytest cases (four isolated observation controls and one additional dashboard/API case). Browser tests verify visible synthetic canaries, omitted unsafe navigation/form images, preserved legitimate defect and export output, unknown heading/error/exception fail-closed behavior, captured Python output and schema rejection; script checks reject a modified report before persistence. API tests assert 422 bodies do not echo canary values. Local execution pending. This is a fixed-fixture output policy, not general PII detection or proof of arbitrary active-page screenshot safety, driver/subprocess log sanitization, historical-data remediation or protection of arbitrary operator-supplied project names. Further M2 privacy/security gates remain required.

## Live browser cancellation (acceptance pending)

Live cancellation acceptance: a separate Docker build target live-cancel-tests installs a test-only sitecustomize hook that pauses the actual worker for 20 seconds after its first verified synthetic form response, with a live Chromium context. The production runtime target does not activate this hook. The disposable acceptance project queues a real form-enabled job and a successor, launches the existing dispatcher in a temporary PowerShell job, requires a persisted form_submitted event and a live Chromium process from Docker top, then requests cancellation via the real API. Host monotonic timing starts before the cancellation POST and ends only after Docker confirms the exact container is absent and the API confirms cancelled. The gate requires less than five seconds, the durable queued/running/cancelling/cancelled timeline, no successful report, and successful successor execution using the unmodified worker with six passing form cases. A local live-cancellation.json records the measured outcome. The dashboard explicitly distinguishes stop requested from confirmed cancellation; expanded browser acceptance inspects the actual cancelled execution and its retained form activity. The existing production dispatcher cancellation mechanism is unchanged.

Maintainer reported 'M1 acceptance: 215 checks passed.' for observation minimization; detailed log, timings and checkout not supplied. New expected gate: 226 script checks (215 + 11), with the existing 63 pytest cases and expanded dashboard assertions. No local execution by agent. This measures a controlled active browser after a real form response, not every possible cancellation race or a guarantee of zero actions between a cancel request and the next dispatcher poll. The live cancellation request is API-driven; existing browser tests exercise the Cancel job button separately. Forced dispatcher loss, shutdown EPIPE diagnostics, broader threat/resource tests and engineering gates remain open. No new runtime dependency, network permission, migration, GitHub Actions, merge or release.

## Dispatcher interruption recovery — validated in isolation

The prior M1 gap for unexpected foreground dispatcher loss is closed for the fixed local fixture workflow. A 2026-12-04 independent run reached `M1 acceptance: 241 checks passed.` It forcibly terminated the dispatcher after a real active-browser `form_submitted` event, observed the exact orphan Chromium container, expired the test lease, restarted reconciliation and verified container absence before advancing the queue. The interrupted job remained failed with `lease_expired_recovered`; its activity and audit records were retained, no successful full report appeared and no form action was retried. A single successor completed with six passing synthetic form cases.

Implementation is fail-closed and idempotent: cleanup is exact-name and Docker-verified, database acknowledgement cannot happen before verification, and expired jobs are quarantined rather than requeued. Multiple expired records are processed sequentially. This does not solve unknown effects for arbitrary external mutations, which remains an M2 blocker requiring explicit mutation idempotency/reset contracts and operator review.

The known Playwright Node `EPIPE` diagnostic during the deliberate one-second teardown test remains open. It did not invalidate the measured budget-exhaustion outcome, but shutdown behavior requires a dedicated correction before external-target work.
