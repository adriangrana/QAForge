"""Durable single-fixture queue; PostgreSQL is authoritative, no browser imports."""
from __future__ import annotations

import argparse
import json
import sys
from uuid import UUID, uuid4

import psycopg

from . import m1_store as store

LEASE_SECONDS = 120
LOCK = 716392
PUBLIC = "id, mode, status, created_at, updated_at, failure_code"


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


def enqueue(key: UUID, mode: str):
    if mode not in {"clean", "defective"}:
        raise ValueError("Invalid fixture mode")
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        existing = conn.execute(
            f"SELECT {PUBLIC} FROM fixture_jobs WHERE idempotency_key=%s", (key,)
        ).fetchone()
        if existing:
            if existing["mode"] != mode:
                raise Conflict("Idempotency key already used with different mode")
            return existing
        count = conn.execute("SELECT count(*) AS n FROM fixture_jobs WHERE status='queued'").fetchone()
        if count["n"] >= 20:
            raise Conflict("Queue full")
        row = conn.execute(
            f"""INSERT INTO fixture_jobs (id,idempotency_key,mode,status)
                VALUES (%s,%s,%s,'queued') RETURNING {PUBLIC}""",
            (uuid4(), key, mode),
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


def list_jobs(limit: int):
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        return conn.execute(
            f"SELECT {PUBLIC} FROM fixture_jobs ORDER BY created_at DESC,id DESC LIMIT %s",
            (limit,),
        ).fetchall()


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
            "SELECT id,mode FROM fixture_jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1"
        ).fetchone()
        if not job:
            return None
        token = uuid4()
        conn.execute(
            """UPDATE fixture_jobs SET status='running', updated_at=clock_timestamp(),
               lease_token=%s, lease_until=clock_timestamp() + %s * interval '1 second'
               WHERE id=%s""", (token, LEASE_SECONDS, job["id"])
        )
        _event(conn, job["id"], "running", "worker_claimed")
        return {**job, "lease_token": token}


def finish(job_id: UUID, token: UUID, report: dict | None, *, stopped: bool):
    """Trusted dispatcher calls only after confirming its browser container exited."""
    if not stopped:
        raise Conflict("Container exit must be verified")
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        row = conn.execute(
            "SELECT status,mode,lease_token FROM fixture_jobs WHERE id=%s", (job_id,)
        ).fetchone()
        if not row or row["lease_token"] != token or row["status"] not in {"running","cancelling"}:
            raise Conflict("Stale or unknown lease")
        if row["status"] == "cancelling":
            return _transition(conn, job_id, "cancelled", "worker_stopped")
        if report is None:
            return _transition(conn, job_id, "failed", "worker_failed", "worker_failed")
        if store.validate_report(report) != (row["mode"] == "defective"):
            raise ValueError("Worker fixture mode mismatch")
        store.insert_report(conn, job_id, report)
        return _transition(conn, job_id, "completed", "report_committed")


def recover(job_id: UUID):
    """Manual acknowledgement after operator independently verifies container removal."""
    with store.connect() as conn:
        _lock(conn)
        _expire(conn)
        row = conn.execute(
            """UPDATE fixture_jobs SET failure_code='lease_expired_recovered',
               updated_at=clock_timestamp()
               WHERE id=%s AND failure_code='lease_expired' RETURNING id""", (job_id,)
        ).fetchone()
        if not row:
            raise Conflict("No expired lease to recover")
        _event(conn, job_id, "failed", "operator_verified_cleanup")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("claim")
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
        elif args.command == "recover":
            recover(args.id)
            result = {"recovered": True}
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
