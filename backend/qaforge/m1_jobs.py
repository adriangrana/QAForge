"""Durable single-fixture queue; PostgreSQL is authoritative, no browser imports."""
from __future__ import annotations

import argparse
import base64
import json
import sys
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from . import m1_store as store
from .regression_export import replay_plan
from .form_export import form_replay_plan
from .semantic import SEMANTIC_VERSION
from .frontier import validate_worker_frontier
from .observation_policy import validate_completed_envelope
from .budgets import normalize, DEFAULTS
from . import api_json_job
from . import m2_api_contracts
from .project_policy import DEFAULT_PROJECT, SCOPES, FORM_SCOPE

LEASE_SECONDS = 120
LOCK = 716392
PUBLIC = "id, mode, status, created_at, updated_at, failure_code, source_run_id, source_state_id, replay_result, max_actions, max_states, max_requests, seconds, project_id, environment_id, frontier, job_kind, api_contract_sha256, api_result, api_result_sha256, api_saved_contract_id"


class Conflict(ValueError):
    pass


def _lock(conn):
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))


def _event(conn, job_id, status, reason):
    conn.execute(
        """INSERT INTO fixture_job_events (job_id, sequence, status, reason)
           SELECT %s, COALESCE(MAX(sequence),0)+1, %s, %s
           FROM fixture_job_events WHERE job_id = %s""",
        (job_id, status, reason, job_id),
    )


def _transition(conn, job_id, status, reason, failure=None):
    row = conn.execute(
        f"""UPDATE fixture_jobs SET status=%s, updated_at=clock_timestamp(),
            failure_code=%s,
            lease_token=CASE WHEN %s='cancelling' THEN lease_token ELSE NULL END,
            lease_until=CASE WHEN %s='cancelling' THEN lease_until ELSE NULL END
            WHERE id=%s RETURNING {PUBLIC}""",
        (status, failure, status, status, job_id),
    ).fetchone()
    _event(conn, job_id, status, reason)
    return row


def _expire(conn):
    # A lost lease is not proof the old container stopped. Fail closed:
    # do not requeue or dispatch another browser until explicit operator recovery.
    rows = conn.execute(
        """SELECT id FROM fixture_jobs WHERE status IN ('running','cancelling')
           AND lease_until <= clock_timestamp()"""
    ).fetchall()
    for row in rows:
        _transition(conn, row["id"], "failed", "lease_expired", "lease_expired")


def enqueue(key: UUID, mode: str, *, source_run_id: UUID | None = None, source_state_id: str | None = None, budget=None, project_id: UUID | None = None, environment_id: UUID | None = None):
    if mode not in {"clean", "defective"}:
        raise ValueError("Invalid fixture mode")
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return _enqueue_locked(conn, key, mode, source_run_id=source_run_id, source_state_id=source_state_id,
                               budget=budget, project_id=project_id, environment_id=environment_id)


def enqueue_api(key, mode, project_id, environment_id, contract_id=None):
    if not key.int or project_id is None or environment_id is None:
        raise ValueError("Explicit scoped API job identity required")
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return _enqueue_locked(conn, key, mode, project_id=project_id, environment_id=environment_id,
                               job_kind="api_json", api_saved_contract_id=contract_id)


def _enqueue_locked(conn, key, mode, *, source_run_id=None, source_state_id=None, budget=None,
                    project_id=None, environment_id=None, job_kind="browser", api_saved_contract_id=None):
    """Caller owns queue advisory lock and transaction; no independent commit."""
    if mode not in {"clean", "defective"}:
        raise ValueError("Invalid fixture mode")
    if job_kind not in ("browser", "api_json"):
        raise ValueError("Unknown job kind")
    contract_digest = None
    if api_saved_contract_id is not None and job_kind != "api_json":
        raise ValueError("Saved contract requires API job")
    if job_kind == "api_json":
        if source_run_id is not None or source_state_id is not None or budget is not None:
            raise ValueError("Fixed synthetic API job only")
        contract_digest = api_json_job.preset_digest()
        if api_saved_contract_id is not None:
            contract = m2_api_contracts.read_locked(conn, project_id, environment_id, api_saved_contract_id)
            contract_digest = contract["contract_sha256"]
    plan = None
    if source_run_id is not None:
        source = conn.execute("SELECT report,project_id,environment_id FROM fixture_runs WHERE id=%s", (source_run_id,)).fetchone()
        if source is None or source_state_id is None:
            raise ValueError("Source finding not found")
        if project_id is not None and project_id != source["project_id"]:
            raise ValueError("Source finding belongs to another project")
        if environment_id is not None and environment_id != source["environment_id"]:
            raise ValueError("Source finding belongs to another environment")
        project_id = source["project_id"]
        environment_id = source["environment_id"]
        if source_state_id.startswith("form:"):
            plan = {"kind": "form", **form_replay_plan(source["report"]["worker"], source_state_id[5:])}
        else:
            plan = replay_plan(source["report"]["worker"], source_state_id)
    elif source_state_id is not None:
        raise ValueError("Source run required")
    if environment_id is not None and project_id is None:
        raise ValueError("Project required with environment")
    project_id = project_id or DEFAULT_PROJECT
    environment_id = environment_id or project_id
    environment = conn.execute(
        """SELECT e.* FROM fixture_environments e JOIN fixture_projects p ON p.id=e.project_id
           WHERE e.project_id=%s AND e.id=%s
             AND (e.scope_version=p.scope_version OR e.scope_version='http-demo-v1')""",
        (project_id, environment_id),
    ).fetchone()
    if not environment or environment["scope_version"] not in SCOPES:
        raise ValueError("Environment not found or unsupported scope")
    if plan is not None and plan.get("kind") == "form" and environment["scope_version"] != FORM_SCOPE:
        raise ValueError("Form replay outside approved environment scope")
    if job_kind == "api_json":
        budget = api_json_job.BUDGET.copy()
        if any(environment[k] < v for k,v in budget.items()):
            raise Conflict("Environment budget insufficient for fixed API contract")
    else:
        budget = normalize({**{k: environment[k] for k in DEFAULTS}, **(budget or {})})
    existing = conn.execute(
        f"SELECT {PUBLIC} FROM fixture_jobs WHERE idempotency_key=%s", (key,)
    ).fetchone()
    if existing:
        if (existing["job_kind"] != job_kind or existing["api_contract_sha256"] != contract_digest
                or existing["api_saved_contract_id"] != api_saved_contract_id
                or existing["mode"] != mode or existing["source_run_id"] != source_run_id
                or existing["source_state_id"] != source_state_id or existing["project_id"] != project_id
                or existing["environment_id"] != environment_id
                or any(existing[k] != v for k,v in budget.items())):
            raise Conflict("Idempotency key already used with different configuration")
        return existing
    count = conn.execute("SELECT count(*) AS n FROM fixture_jobs WHERE status='queued'").fetchone()
    if count["n"] >= 20:
        raise Conflict("Queue full")
    row = conn.execute(
        f"""INSERT INTO fixture_jobs (id,idempotency_key,mode,status,source_run_id,source_state_id,replay_plan,
            max_actions,max_states,max_requests,seconds,project_id,environment_id,job_kind,api_contract_sha256,api_saved_contract_id)
            VALUES (%s,%s,%s,'queued',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {PUBLIC}""",
        (uuid4(), key, mode, source_run_id, source_state_id, Jsonb(plan) if plan is not None else None,
         budget["max_actions"], budget["max_states"], budget["max_requests"], budget["seconds"], project_id, environment_id,
         job_kind, contract_digest, api_saved_contract_id),
    ).fetchone()
    _event(conn, row["id"], "queued", "operator_requested")
    return row


def get(job_id: UUID):
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return conn.execute(
            f"SELECT {PUBLIC} FROM fixture_jobs WHERE id=%s", (job_id,)
        ).fetchone()


def list_jobs(limit: int, project_id: UUID | None = None, environment_id: UUID | None = None):
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return conn.execute(
            f"SELECT {PUBLIC} FROM fixture_jobs WHERE (%s::uuid IS NULL OR project_id=%s) AND (%s::uuid IS NULL OR environment_id=%s) ORDER BY created_at DESC,id DESC LIMIT %s",
            (project_id, project_id, environment_id, environment_id, limit),
        ).fetchall()


def list_api_jobs(project_id, environment_id):
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return conn.execute(
            f"""SELECT {PUBLIC} FROM fixture_jobs
                WHERE project_id=%s AND environment_id=%s AND job_kind='api_json'
                ORDER BY created_at DESC,id DESC LIMIT 50""", (project_id,environment_id)).fetchall()


def events(job_id: UUID, after: int):
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        if not conn.execute("SELECT 1 FROM fixture_jobs WHERE id=%s", (job_id,)).fetchone():
            return None
        return conn.execute(
            """SELECT sequence,status,reason,occurred_at FROM fixture_job_events
               WHERE job_id=%s AND sequence>%s ORDER BY sequence LIMIT 100""",
            (job_id, after),
        ).fetchall()


def cancel(job_id: UUID):
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        row = conn.execute(
            f"SELECT {PUBLIC} FROM fixture_jobs WHERE id=%s", (job_id,)
        ).fetchone()
        if not row:
            return None
        if row["status"] == "queued":
            return _transition(conn, job_id, "cancelled", "cancelled_before_claim")
        if row["status"] == "running":
            return _transition(conn, job_id, "cancelling", "cancel_requested")
        return row


def _api_contract_bytes(conn, row):
    if row["api_saved_contract_id"] is None:
        raw = api_json_job.preset_bytes()
    else:
        saved = m2_api_contracts.read_locked(conn, row["project_id"], row["environment_id"],
                                            row["api_saved_contract_id"])
        raw = saved["contract_json"].encode("ascii")
    if api_json_job.compile_contract(raw)[0] != row["api_contract_sha256"]:
        raise ValueError("API contract digest mismatch")
    return raw


def claim():
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        if conn.execute(
            """SELECT 1 FROM fixture_jobs WHERE status IN ('running','cancelling')
               OR failure_code='lease_expired' LIMIT 1"""
        ).fetchone():
            return None
        job = conn.execute(
            "SELECT id,mode,replay_plan,job_kind,api_contract_sha256,api_saved_contract_id,max_actions,max_states,max_requests,seconds,project_id,environment_id, (SELECT scope_version FROM fixture_environments WHERE id=fixture_jobs.environment_id AND project_id=fixture_jobs.project_id) AS scope_version FROM fixture_jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1"
        ).fetchone()
        if not job:
            return None
        if job["job_kind"] == "api_json":
            try:
                raw = _api_contract_bytes(conn, job)
            except ValueError:
                _transition(conn, job["id"], "failed", "invalid_api_contract", "invalid_api_contract")
                return None
            if job["api_saved_contract_id"] is not None:
                job["api_contract_base64"] = base64.b64encode(raw).decode("ascii")
        token = uuid4()
        conn.execute(
            """UPDATE fixture_jobs SET status='running', updated_at=clock_timestamp(),
               lease_token=%s, lease_until=clock_timestamp() + %s * interval '1 second'
               WHERE id=%s""", (token, LEASE_SECONDS, job["id"])
        )
        _event(conn, job["id"], "running", "worker_claimed")
        return {**job, "lease_token": token}


def authorize_start(job_id: UUID, token: UUID):
    """Recheck the live claim after inert container creation, before Docker start.

    The Windows host dispatcher mutex spans claim/create/start/cleanup; this
    transaction alone would not fence a delayed Docker request.
    """
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        row = conn.execute("SELECT status,lease_token FROM fixture_jobs WHERE id=%s",
                           (job_id,)).fetchone()
        if not row or row["lease_token"] != token or row["status"] not in {"running", "cancelling"}:
            # Return normally so an expiration observed here is committed.
            return {"authorized": False, "reason": "stale_lease"}
        return {"authorized": row["status"] == "running",
                "reason": "running" if row["status"] == "running" else "cancel_requested"}


def finish(job_id: UUID, token: UUID, report: dict | None, *, stopped: bool):
    """Trusted dispatcher calls only after confirming its browser container exited."""
    if not stopped:
        raise Conflict("Container exit must be verified")
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        row = conn.execute(
            "SELECT status,mode,lease_token,replay_plan,job_kind,api_contract_sha256,api_saved_contract_id,max_actions,max_states,max_requests,seconds,project_id,environment_id FROM fixture_jobs WHERE id=%s", (job_id,)
        ).fetchone()
        if not row or row["lease_token"] != token or row["status"] not in {"running","cancelling"}:
            raise Conflict("Stale or unknown lease")
        if row["status"] == "cancelling":
            return _transition(conn, job_id, "cancelled", "worker_stopped")
        if report is None:
            return _transition(conn, job_id, "failed", "worker_failed", "worker_failed")
        if row["job_kind"] == "api_json":
            try:
                raw = _api_contract_bytes(conn, row)
                result = api_json_job.validate_result(report, row["mode"], row["api_contract_sha256"], raw)
                digest = api_json_job.result_digest(result)
            except (ValueError, TypeError):
                return _transition(conn, job_id, "failed", "invalid_api_report", "invalid_api_report")
            completed = conn.execute(
                f"""UPDATE fixture_jobs SET status='completed', updated_at=clock_timestamp(),
                    lease_token=NULL,lease_until=NULL,api_result=%s,api_result_sha256=%s
                    WHERE id=%s RETURNING {PUBLIC}""",
                (Jsonb(result), digest, job_id)).fetchone()
            _event(conn, job_id, "completed", "api_contract_committed")
            return completed
        if row["job_kind"] != "browser":
            raise ValueError("Unknown job kind")
        supervisor, worker = report.get("supervisor"), report.get("worker")
        if not isinstance(supervisor, dict):
            raise ValueError("Invalid supervisor report")
        # A deadline can expire before a child writes its report.
        exhausted = supervisor.get("status") == "budget_exhausted"
        if worker is not None:
            if (not isinstance(worker, dict) or worker.get("fixture") != "http-demo-v1"
                    or worker.get("sandbox_requested") is not True
                    or worker.get("defective") is not (row["mode"] == "defective")):
                raise ValueError("Invalid bounded worker report")
            for field, limit in (("actions", "max_actions"), ("requests", "max_requests")):
                if type(worker.get(field)) is not int or not 0 <= worker[field] <= row[limit]:
                    raise ValueError("Worker exceeded job budget")
            if not isinstance(worker.get("states"), list) or len(worker["states"]) > row["max_states"]:
                raise ValueError("Worker exceeded state budget")
            if supervisor.get("status") == "worker_failed" and supervisor.get("returncode") == 2:
                exhausted = exhausted or worker.get("status") == "budget_exhausted"
        if exhausted:
            if (worker is not None and row["replay_plan"] is None
                    and worker.get("status") == "budget_exhausted"
                    and "frontier" in worker):
                summary = validate_worker_frontier(worker, max_states=row["max_states"])
                conn.execute("UPDATE fixture_jobs SET frontier=%s WHERE id=%s",
                             (Jsonb(summary), job_id))
            return _transition(conn, job_id, "failed", "budget_exhausted", "budget_exhausted")
        if supervisor.get("status") != "completed":
            return _transition(conn, job_id, "failed", "worker_failed", "worker_failed")
        validate_completed_envelope(report)
        if row["replay_plan"] is not None:
            if row["replay_plan"].get("kind") == "form":
                result = validate_form_replay(report, row["replay_plan"], row["mode"])
            else:
                if "form_suite" in worker or "form_replay" in worker or worker.get("transport_audit", {}).get("form_posts", 0):
                    raise ValueError("Focused navigation replay cannot submit forms")
                result = validate_replay(report, row["replay_plan"], row["mode"])
            conn.execute("UPDATE fixture_jobs SET replay_result=%s WHERE id=%s",
                         (Jsonb(result), job_id))
            return _transition(conn, job_id, "completed", "replay_committed")
        if "form_replay" in worker:
            raise ValueError("Focused form result cannot be imported as full report")
        if worker.get("semantic_version") != SEMANTIC_VERSION:
            raise ValueError("Full job missing semantic discovery version")
        if store.validate_report(report) != (row["mode"] == "defective"):
            raise ValueError("Worker fixture mode mismatch")
        validate_worker_frontier(worker, max_states=row["max_states"], completed=True)
        store.insert_report(conn, job_id, report, project_id=row["project_id"], environment_id=row["environment_id"])
        return _transition(conn, job_id, "completed", "report_committed")


def validate_replay(report: dict, plan: dict, mode: str) -> dict:
    supervisor, worker = report.get("supervisor"), report.get("worker")
    if (not isinstance(supervisor, dict) or not isinstance(worker, dict)
            or supervisor.get("status") != "completed" or supervisor.get("returncode") != 0
            or worker.get("fixture") != "http-demo-v1" or worker.get("status") != "completed"
            or worker.get("sandbox_requested") is not True
            or worker.get("defective") is not (mode == "defective")
            or worker.get("replay_path") != plan["path"]
            or worker.get("states") != [] or worker.get("findings") != []
            or worker.get("transitions") != []
            or worker.get("actions") != 2 * (1 + len(plan["path"]))):
        raise ValueError("Invalid supervised replay report")
    observations = worker.get("observations")
    if not isinstance(observations, list) or len(observations) != 2:
        raise ValueError("Two replay observations required")
    results = []
    for state in observations:
        if (not isinstance(state, dict) or state.get("url") != plan["url"]
                or state.get("path") != plan["path"]
                or type(state.get("status")) is not int
                or not isinstance(state.get("signals"), list)
                or not all(isinstance(s, str) for s in state["signals"])):
            raise ValueError("Invalid replay observation")
        results.append({"http_status": state["status"], "signals": state["signals"]})
    if all(r == {"http_status": plan["http_status"], "signals": plan["signals"]} for r in results):
        outcome = "reproduced"
    elif all(r == {"http_status": 200, "signals": []} for r in results):
        outcome = "not_observed"
    else:
        outcome = "diverged"
    return {"outcome": outcome, "path": plan["path"], "observations": results,
            "actions": worker["actions"], "expected": plan["signals"]}


def validate_form_replay(report: dict, plan: dict, mode: str) -> dict:
    supervisor, worker = report.get("supervisor"), report.get("worker")
    if (not isinstance(supervisor, dict) or not isinstance(worker, dict)
            or supervisor.get("status") != "completed" or supervisor.get("returncode") != 0
            or worker.get("fixture") != "http-demo-v1" or worker.get("status") != "completed"
            or worker.get("sandbox_requested") is not True
            or worker.get("defective") is not (mode == "defective")
            or worker.get("states") != [] or worker.get("findings") != []
            or worker.get("transitions") != [] or worker.get("actions") != 8
            or worker.get("denials") != []
            or "form_suite" in worker or "replay_path" in worker):
        raise ValueError("Invalid supervised form replay")
    result = worker.get("form_replay")
    audit = worker.get("transport_audit")
    if (not isinstance(result, dict) or set(result) != {"id", "observations"}
            or result["id"] != plan["id"] or not isinstance(result["observations"], list)
            or len(result["observations"]) != 2
            or any(type(s) is not int or s not in (200, 400, 409, 500) for s in result["observations"])
            or not isinstance(audit, dict) or audit.get("form_posts") != 2
            or audit.get("denied") != 0 or audit.get("budget_denied") != 0):
        raise ValueError("Invalid form replay observations or transport")
    statuses = result["observations"]
    if statuses == [plan["observed"]] * 2:
        outcome = "reproduced"
    elif statuses == [plan["expected"]] * 2:
        outcome = "not_observed"
    else:
        outcome = "diverged"
    return {"kind": "form", "case_id": plan["id"], "outcome": outcome,
            "actions": worker["actions"], "expected_status": plan["expected"],
            "original_status": plan["observed"], "observations": statuses}


def recover(job_id: UUID):
    """Manual/host reconciliation after independently verifying container removal."""
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        row = conn.execute(
            """UPDATE fixture_jobs SET failure_code='lease_expired_recovered',
               updated_at=clock_timestamp()
               WHERE id=%s AND status='failed' AND failure_code='lease_expired' RETURNING id""", (job_id,)
        ).fetchone()
        if row:
            _event(conn, job_id, "failed", "dispatcher_loss_cleanup_verified")
            return {"id": job_id, "recovered": True}
        existing = conn.execute(
            "SELECT id FROM fixture_jobs WHERE id=%s AND status='failed' AND failure_code='lease_expired_recovered'",
            (job_id,),
        ).fetchone()
        if existing:
            return {"id": job_id, "recovered": True, "idempotent": True}
        raise Conflict("No expired lease to recover")


def expired_leases():
    """List jobs whose lease expired and still require verified orphan cleanup."""
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return conn.execute(
            f"SELECT {PUBLIC} FROM fixture_jobs WHERE status='failed' AND failure_code='lease_expired' ORDER BY updated_at,id"
        ).fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("claim")
    subs.add_parser("expired-leases")
    start = subs.add_parser("authorize-start")
    start.add_argument("id", type=UUID)
    start.add_argument("token", type=UUID)
    f = subs.add_parser("finish")
    f.add_argument("id", type=UUID)
    f.add_argument("token", type=UUID)
    f.add_argument("--stopped", action="store_true", required=True)
    f.add_argument("--failed", action="store_true")
    r = subs.add_parser("recover")
    r.add_argument("id", type=UUID)
    r.add_argument("--verified-container-removed", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.command == "claim":
            result = claim()
        elif args.command == "expired-leases":
            result = expired_leases()
        elif args.command == "authorize-start":
            result = authorize_start(args.id, args.token)
        elif args.command == "recover":
            result = recover(args.id)
        else:
            report = None
            if not args.failed:
                raw = sys.stdin.buffer.read(store.MAX_REPORT_BYTES + 1)
                if len(raw) > store.MAX_REPORT_BYTES:
                    raise ValueError("Report too large")
                report = json.loads(raw.decode("utf-8-sig"))
            result = finish(args.id, args.token, report, stopped=args.stopped)
        print(json.dumps(result, default=str))
    except (ValueError, TypeError, psycopg.Error):
        print("Job command rejected or database unavailable", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
