# Development progress

## Current baseline — 2026-12-04

Status: **design only (D)**. No runnable QAForge implementation, build, automated tests or runtime verification has been established by this documentation change.

Existing repository baseline: initial commit `c29ac720d1b996bafc6b45fbf69b5e270865bca7`, README and MIT license. Preserve the license.

### Completed in planning

- Product scope and non-goals defined.
- Modular LLM-free architecture and Mermaid system/lifecycle diagrams documented.
- Safety model, trust boundaries, oracle and validation contracts defined.
- Milestones M0–M4 and measurable acceptance gates defined.

### Milestones

| Milestone | Status | Evidence |
| --- | --- | --- |
| M0 CLI autonomous demo | Not started | D |
| M1 local MVP dashboard | Not started | D |
| M2 staging / regression | Not started | D |
| M3 continuous testing / integrations | Not started | D |
| M4 production readiness | Not started | D |

### Next action

Read AGENTS.md and the design documents. Implement M0 end-to-end using a controlled local fixture. Record the actual commands and evidence. Do not start broad M1 scaffolding or test an external target before M0 acceptance.

### Open design decisions / limits

- Select verified dependency versions, lockfile tooling and reference environment during M0.
- Confirm enforced worker egress mechanism on supported local operating systems; external-target runs remain disabled until M2 safety gates pass.
- Demo defect fixture, browser performance and cancellation thresholds remain unmeasured.
- No arbitrary business rules can be inferred from DOM; explicit oracles/contract configuration are required for such claims.
- The initial technology choices are proposed, subject to evidence-backed ADRs.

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
