# QAForge agent instructions

## Mission

Build an autonomous QA robot for authorized web applications. Runtime must be independent of LLMs, embeddings and external AI services. AI coding assistants are development tools only. Use deterministic algorithms, typed state graphs, rules, contracts and seeded generation. No token billing during product operation.

## Required reading and workflow

1. Read docs/HANDOFF.md first for the current checkpoint, then docs/PROGRESS.md for chronological evidence. Identify the current milestone, exact candidate, outstanding gates and operator constraints before modifying anything.
2. Read docs/IMPLEMENTATION_PLAN.md, docs/ARCHITECTURE.md, docs/REQUIREMENTS.md, docs/SECURITY.md and docs/VALIDATION_PLAN.md as relevant.
3. Inspect current files and git status before editing. Preserve existing work and license. Do not repeat a full audit at every checkpoint.
4. Deliver the smallest end-to-end slice of the current milestone. Implement, run, observe, test and correct. Do not merely produce plans or mock interfaces.
5. Run focused regressions and full relevant suites; group operator validation into a single milestone batch where practical, rather than requesting separate intermediate runs. Record exact commands, failures and limitations. Update PROGRESS.md and the current README status at each functional checkpoint; update the relevant architecture, requirements, security, roadmap and validation docs when contracts or gates change. Preserve historical evidence and distinguish implemented, executed and accepted. Create a local commit, stop at the agreed acceptance gate and provide a concise handoff.
6. Do not push, publish, open external issues, deploy publicly or mutate remote services unless explicitly authorized.

## Mandatory documentation and continuity

Maintainer instruction (2026-12-07): every substantive implementation, fix, failed attempt, validation result, design decision and scope change must leave a durable repository record. A chat transcript alone is not a handoff. This applies to human maintainers and every coding assistant.

- Append chronological evidence to docs/PROGRESS.md; preserve prior results and supersede outdated conclusions explicitly.
- Update docs/HANDOFF.md at every checkpoint, including when blocked: milestone, branch and exact code revision, working vs unverified features, schema and workspace status, exact next commands, prerequisites, blockers and next implementation step.
- Update README.md status and affected architecture, requirements, security, roadmap, validation, backup and ADR documents when behavior or decisions change.
- Record actual commands, platform, test counts, failures/skips, evidence provenance/level, artifact references and unexecuted tests. Distinguish owner-reported evidence from agent-executed tests and implementation from acceptance.
- Record design rationale, compatibility/migration consequences, security constraints and known limitations. No invented results or milestone completion from focused tests alone.
- Keep code and corresponding documentation together where practical. No substantive work is considered handed off until records are updated. Never store secrets, private backups, raw customer data or operator tokens in Git.
- Use Git Bash commands for Windows reference-host handoffs, invoking PowerShell explicitly for existing .ps1 scripts. Check the actual HEAD and clean working tree before changing revision.

## Hard constraints

- Only test explicitly authorized targets. M0/M1 use the isolated demo; external target execution remains disabled until M2 egress/scope gates.
- Enforce action and network policy independently; deny unknown actions and destinations. No arbitrary execution of target content, unauthorized writes, high-risk operations, credential guessing, CAPTCHA bypass or unbounded scanning.
- Never commit secrets, raw customer data, authentication state or private artifacts. Sanitize output or omit when redaction cannot be guaranteed.
- No invented test results, metrics, evidence, coverage or business expectations. A suspected anomaly is not a confirmed bug. A generated test is not a passed test. A fixture result is not live-client validation.
- Never weaken acceptance criteria or security checks to make tests pass. Changes to requirements/architecture require explicit rationale and recorded evidence.
- No silent selector healing, auto-approval of baselines or unsafe blind retries. Use typed actions and fixed export templates.

## Engineering conventions

- Modular Python domain core shared by API and worker; infrastructure adapters depend on core, never reverse. React/TypeScript UI consumes versioned API.
- Keep dependencies minimal and pinned; choose verified compatible versions. No speculative packages, duplicate engines, global browser handles or empty future scaffolding.
- Favor explicit types, dependency injection at boundaries, small cohesive modules, strict validation, meaningful error codes, idempotency and structured sanitized logs.
- Deterministic seeded planning; persist observations, intent, outcomes, policy version and evidence. External sites may be nondeterministic; report divergence and flakes.
- Tests: positive/negative cases, property tests for invariants, fixture integration, actual E2E for user workflow. Use demo with intentional defects and clean control. Security bypass is release blocker.
- UI must use real persisted data, clearly label pending/blocked/skipped outcomes and expose budget/cancel controls. Do not represent planned features as operational.

## Efficiency and stopping conditions

Work in bounded milestones, not an infinite agent loop. Reuse existing architecture and regression fixtures; inspect only relevant files, minimize repetitive logs and avoid repeatedly executing expensive matrices when focused tests suffice. Run full relevant suites at milestone gates. Prefer working features and concise mandatory handoff records over speculative refactoring or duplicated documentation.

If blocked by missing access, permissions, policy or evidence, record the exact blocker. Continue independent work only within the agreed scope. Ask for user intervention when truly required; do not bypass the blocker. Never claim background work continues after handoff.

Start M0 if no implementation exists. The first deliverable is a working local autonomous run that discovers a seeded defect, reproduces it and records evidence, with clean and scope-denial controls.
