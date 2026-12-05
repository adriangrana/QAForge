# ADR-001 — Local M1 orchestration and progress transport

Status: **Proposed; maintainer approval required.**
Date: 2026-12-05

## Context

The initial roadmap specifies Redis/Celery and WebSockets. The implemented local fixture MVP instead uses PostgreSQL as both source of truth and exclusive durable job queue, a trusted foreground Windows host dispatcher that launches a restricted Docker worker, and REST cursor polling. The owner reported full M1 acceptance of 273 checks (qaforge-m1-test-c3e09d2f); individual pytest output and exact checkout for this run were not supplied. Earlier detailed fixture evidence confirms persisted events, idempotency, actual browser cancellation, verified container removal, dispatcher loss recovery and replay/export. These are local fixture observations, not production-scale or multi-host guarantees.

## Proposed decision

Retain the implemented architecture for M1, explicitly replacing the roadmap's transport choices for the local reference platform only.

- PostgreSQL transactional claim/finish and advisory locking; one active job globally, durable sequenced events and fixed lease expiry.
- Trusted Windows host dispatcher with project mutex, exact immutable container identity and start authorization; no Docker socket in API or browser worker.
- Expired lease fails closed, interrupted job remains failed; dispatch resumes only after verified orphan cleanup. No blind retry or distributed fencing claim.
- REST cursor polling of lifecycle/activity, with persisted report retrieval. No WebSocket service required for the local operator.
- PostgreSQL stores completed report JSON and bounded PNG evidence; local copies retained unless explicitly verified and pruned. Logical backup verification uses fresh isolated PostgreSQL.

## Alternatives and tradeoffs

Redis/Celery can be appropriate for multiple workers and distributed scheduling, but adds a broker, configuration, acknowledgement/retry semantics and another recovery boundary. WebSockets can reduce polling overhead and improve latency but add connection lifecycle, authorization and reconnect behavior. Neither solves safety of an already launched browser or ambiguous mutation by itself. Existing measured local execution and cancellation gates justify not introducing these components solely to satisfy the original stack choice.

Costs of the chosen design: single Windows host and cooperative dispatchers, single active run, foreground operator process, polling latency and DB read load, no autonomous background service, no multi-tenant boundary, no automatic retry/resume of interrupted execution. Trusted host administrators and legacy dispatchers can bypass cooperative locking. Operational scalability has not been demonstrated.

## Revisit criteria

Reassess before multi-host/multi-worker scheduling, unattended service operation, public deployment or measured polling/queue contention. M2 external-target authorization/egress, identity and redaction remain independent mandatory gates. This ADR does not approve any external target or relax the safety contract.

## Acceptance

Maintainer explicitly approves the local architectural deviation or requests implementation of the original transport stack. Until then this is a proposal, not an accepted decision. Do not merge, tag, release or mark M1 complete on the basis of test count alone.
