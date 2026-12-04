# QAForge

**Autonomous testing. Deterministic intelligence. No LLM required.**

QAForge is an autonomous QA automation platform designed to explore web applications, generate and execute tests, detect and reproduce bugs, and continuously monitor regressions using deterministic algorithms, without relying on LLMs or external AI services.

> **Status: M1 persistence/API and lifecycle validated; first React dashboard pending local acceptance.** M0 passed 38 local Docker tests and the second M1 slice passed 54 integration checks (maintainer-reported). M1 adds durable fixture jobs, local API, trusted host dispatcher and first same-origin dashboard. No arbitrary targets or release yet. See [development progress](docs/PROGRESS.md).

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
| M0 | Autonomous CLI run against controlled demo | Functional gate passed; reviewed |
| M1 | Local dashboard, generation, replay, durable results | In progress — persistence/API slice |
| M2 | Authorized staging targets and regression engine | Planned |
| M3 | Scheduled QA, visual/accessibility testing, integrations | Planned |
| M4 | Scaling, hardening and production readiness | Planned |

Each milestone has executable acceptance criteria, not just component checklists. M0 was reviewed and M1 is in progress.

## Documentation

- [Requirements](docs/REQUIREMENTS.md)
- [Complete system architecture](docs/ARCHITECTURE.md)
- [Implementation roadmap](docs/IMPLEMENTATION_PLAN.md)
- [Validation and acceptance plan](docs/VALIDATION_PLAN.md)
- [Security and safe autonomy](docs/SECURITY.md)
- [Development progress](docs/PROGRESS.md)
- [Agent development instructions](AGENTS.md)

## Development

The offline fixture prototype can be run locally in a Python virtual environment. From Bash/Git Bash at the repository root:

```bash
python -m pip install -r backend/requirements.txt
python -m playwright install chromium
PYTHONPATH=backend python -m qaforge.demo --output artifacts/defective.json
python -m pytest -q
```

### Reference Docker validation

From the repository root on the M0 feature branch:

```powershell
docker build -f infra/Dockerfile.m0 -t qaforge-m0 .
docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m qaforge-m0
```

The default command runs the three suites separately: regression (28), HTTP acceptance (4), isolated acceptance (6). Keep runtime network isolation and Chromium sandbox enabled.

See [M0 validation and limitations](docs/M0_VALIDATION.md) for the results and outstanding engineering checks. This prototype accepts no arbitrary target URLs. Read AGENTS.md and [M1 validation](docs/M1_VALIDATION.md) for the next acceptance gate.

### M1 first increment

On the M1 branch, run the disposable local integration gate from PowerShell:

```powershell
.\scripts\Test-M1.ps1
```

See [M1 validation](docs/M1_VALIDATION.md) for prerequisites, API routes and limitations.

## License

[MIT](LICENSE).


For a local dashboard review after acceptance, run `scripts/Start-M1.ps1` from PowerShell and open http://127.0.0.1:18080/. Enter the operator token printed by the launcher; keep the foreground dispatcher running. See [M1 validation](docs/M1_VALIDATION.md) for credential handling and limitations.
