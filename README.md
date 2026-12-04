# QAForge

**Autonomous testing. Deterministic intelligence. No LLM required.**

QAForge is an autonomous QA automation platform designed to explore web applications, generate and execute tests, detect and reproduce bugs, and continuously monitor regressions using deterministic algorithms, without relying on LLMs or external AI services.

> **Status: design phase.** The architecture and implementation roadmap are documented. The runtime, dashboard and test engine are not yet implemented. See [development progress](docs/PROGRESS.md).

## Vision

Configure an authorized application, define the robot's scope and limits, and start a bounded autonomous run. QAForge is intended to discover states, generate test cases, execute them, reproduce failures, save evidence and build a reusable regression suite. Scheduled runs extend this into continuous QA.

No AI provider or token billing at runtime. Hosting, browser execution and storage still consume resources. The robot cannot infer arbitrary business rules: contracts, explicit assertions and reproducible technical oracles determine what constitutes a confirmed defect.

## Architecture

```mermaid
flowchart TB
    USER["Operator / CI"] --> CONTROL["React dashboard / CLI / FastAPI"]
    CONTROL --> SCHED["Scheduler and durable run lifecycle"]
    SCHED --> WORKER["Isolated Playwright workers"]
    CONTROL --> POLICY["Authorization, action and network policy"]
    subgraph ENGINE["Autonomous engine — no LLM"]
        EX["Discover states / semantic controls"] --> GRAPH["State graph and coverage frontier"]
        GRAPH --> GEN["Seeded test generation"]
        GEN --> CHECK["Action authorization"]
        CHECK --> RUN["Browser execution"]
        RUN --> EX
        RUN --> ORACLE["Contract / technical oracle"]
        ORACLE --> REPLAY["Reproduce and deduplicate"]
        REPLAY --> REG["Regression tests and evidence"]
        REPLAY --> GRAPH
    end
    WORKER --> EX
    POLICY --> CHECK
    RUN --> EGRESS["Enforced scoped egress"]
    POLICY --> EGRESS
    EGRESS --> TARGET["Authorized application"]
    GRAPH --> DB[("PostgreSQL")]
    REPLAY --> DB
    REG --> ART[("Sanitized artifact storage")]
    DB --> CONTROL
    DB --> REPORT["Reports / optional issue outbox"]
    REPORT --> INTEGRATIONS["GitHub / Jira / Azure DevOps"]
```

See the [complete architecture and run lifecycle diagrams](docs/ARCHITECTURE.md).

## Planned capabilities

- Bounded state-graph exploration and coverage-guided prioritization.
- Automated form, boundary, equivalence and combinatorial tests.
- Browser and API testing against authorized scopes and explicit contracts.
- Technical and contract defect detection, reproducible findings, deduplication and evidence.
- Exportable Playwright regression tests, history, accessibility and visual regression.
- Live dashboard, cancellation, schedules and optional CI/CD/issue integrations.

## Proposed technology stack

| Layer | Technology |
| --- | --- |
| Dashboard | React, TypeScript, Vite |
| Control plane / core | FastAPI, Python |
| Browser automation | Playwright |
| Persistence | PostgreSQL |
| Job transport | Redis, Celery |
| Progress | WebSocket + persisted event replay |
| Deployment | Docker Compose, local-first |
| CI | GitHub Actions |

Dependency versions will be verified and pinned during implementation. Start with a modular monolith and independent browser workers, not microservices.

## Roadmap

| Milestone | Deliverable | Status |
| --- | --- | --- |
| M0 | Autonomous CLI run against controlled demo | Planned |
| M1 | Local dashboard, generation, replay, durable results | Planned |
| M2 | Authorized staging targets and regression engine | Planned |
| M3 | Scheduled QA, visual/accessibility testing, integrations | Planned |
| M4 | Scaling, hardening and production readiness | Planned |

Each milestone has executable acceptance criteria, not just component checklists. Start with M0.

## Documentation

- [Requirements](docs/REQUIREMENTS.md)
- [Complete system architecture](docs/ARCHITECTURE.md)
- [Implementation roadmap](docs/IMPLEMENTATION_PLAN.md)
- [Validation and acceptance plan](docs/VALIDATION_PLAN.md)
- [Security and safe autonomy](docs/SECURITY.md)
- [Development progress](docs/PROGRESS.md)
- [Agent development instructions](AGENTS.md)

## Development

Implementation has not begun. There are no installation commands or working releases to advertise yet. Contributors and coding agents should read AGENTS.md, then implement the current milestone in PROGRESS.md and run the acceptance checks. Use only controlled fixtures or explicitly authorized targets under enforced policy.

## License

[MIT](LICENSE).
