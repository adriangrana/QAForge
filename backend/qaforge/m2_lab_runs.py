"""One-use controlled lab requests on the existing immutable policy/session ledger.

No schema change, network operation or Docker access. A reserved lab policy
is a launch request only through this explicit endpoint. The trusted local
dispatcher exclusively owns provisioning. Ordinary targets remain disabled.
"""
import json
import sys
from uuid import UUID

from . import m1_store as store
from . import m2_targets as targets
from .lab_profile import ORIGINS, PATHS, REQUESTS, SECONDS, HOURS, lab_scope, require_lab_policy
from .target_authorization import ReadPolicy
from .target_configuration import present

SELECT = """SELECT p.*,s.id AS session_id,s.requests_used,s.deadline_at,s.closed_at,s.close_reason,
                   r.report_sha256
            FROM target_read_policies p
            LEFT JOIN target_read_sessions s ON s.target_id=p.id
            LEFT JOIN target_static_reports r ON r.session_id=s.id"""
ORIGIN_VALUES = tuple(ORIGINS.values())


def _view(row, now):
    profile = require_lab_policy(row)
    policy = present(row, now)
    if row["report_sha256"] is not None:
        state = "completed"
    elif row["session_id"] is not None and row["closed_at"] is None:
        if row["deadline_at"] <= now:
            state = "interrupted"
        else:
            state = "revoking" if row["revoked_at"] is not None else "running"
    elif row["close_reason"] == "failed":
        state = "failed"
    elif row["revoked_at"] is not None or row["close_reason"] == "cancelled":
        state = "revoked"
    elif row["close_reason"] == "completed":
        state = "finalizing"
    else:
        state = "queued" if policy["status"] == "approved" else policy["status"]
    return {key: row[key] for key in ("id", "project_id", "environment_id", "origin",
            "policy_sha256", "created_at", "expires_at", "session_id", "report_sha256", "deadline_at", "close_reason")} | {
                "profile": profile, "status": state, "requests_used": row["requests_used"] or 0,
                "max_requests": REQUESTS, "seconds": SECONDS, "external_execution": False}


def _row(conn, project_id, environment_id, target_id):
    return conn.execute(SELECT + """ WHERE p.project_id=%s AND p.environment_id=%s
                     AND p.id=%s AND p.origin=ANY(%s)""",
                        (project_id, environment_id, target_id, list(ORIGIN_VALUES))).fetchone()


def get(project_id, environment_id, target_id):
    with store.connect() as conn:
        targets._lock_environment(conn, project_id, environment_id)
        row = _row(conn, project_id, environment_id, target_id)
        if row is None:
            raise targets.TargetMissing("Lab request not found")
        return _view(row, targets._now(conn))


def list_runs(project_id, environment_id):
    with store.connect() as conn:
        targets._lock_environment(conn, project_id, environment_id)
        now = targets._now(conn)
        rows = conn.execute(SELECT + """ WHERE p.project_id=%s AND p.environment_id=%s
                   AND p.origin=ANY(%s) ORDER BY p.created_at DESC,p.id DESC""",
                            (project_id, environment_id, list(ORIGIN_VALUES))).fetchall()
        return [_view(row, now) for row in rows]


def enqueue(project_id, environment_id, target_id, profile):
    scope = lab_scope(profile)
    if type(target_id) is not UUID or not target_id.int:
        raise ValueError("Invalid lab request key")
    policy = ReadPolicy(project_id, environment_id, scope, REQUESTS)
    with store.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716394)")
        targets._lock_environment(conn, project_id, environment_id)
        env = conn.execute("SELECT max_states,max_requests,seconds FROM fixture_environments WHERE id=%s AND project_id=%s",
                           (environment_id, project_id)).fetchone()
        existing = conn.execute("SELECT * FROM target_read_policies WHERE id=%s", (target_id,)).fetchone()
        if existing:
            row = _row(conn, project_id, environment_id, target_id)
            if row is None or row["policy_sha256"] != policy.digest or require_lab_policy(row) != profile:
                raise targets.TargetConflict("Lab request key already used")
            return _view(row, targets._now(conn))
        if env["max_states"] < REQUESTS or env["max_requests"] < REQUESTS or env["seconds"] < SECONDS:
            raise targets.TargetConflict("Environment budget insufficient for fixed lab")
        count = conn.execute("SELECT count(*) AS n FROM target_read_policies WHERE project_id=%s AND environment_id=%s",
                             (project_id, environment_id)).fetchone()["n"]
        if count >= targets.MAX_PROPOSALS:
            raise targets.TargetConflict("Target proposal limit reached")
        queued = conn.execute("""SELECT count(*) AS n FROM target_read_policies p
                    WHERE p.origin=ANY(%s) AND p.revoked_at IS NULL
                    AND p.expires_at>clock_timestamp()
                    AND NOT EXISTS (SELECT 1 FROM target_read_sessions s WHERE s.target_id=p.id)""",
                              (list(ORIGIN_VALUES),)).fetchone()["n"]
        if queued >= 20:
            raise targets.TargetConflict("Lab queue full")
        now = targets._now(conn)
        conn.execute("""INSERT INTO target_read_policies
            (id,project_id,environment_id,origin,paths,max_requests,validity_hours,policy_sha256,created_at,approved_at,expires_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::timestamptz + interval '1 hour')""",
                     (target_id, project_id, environment_id, scope.origin, list(PATHS), REQUESTS, HOURS,
                      policy.digest, now, now, now))
        return _view(_row(conn, project_id, environment_id, target_id), now)


def revoke(project_id, environment_id, target_id):
    # Same environment -> target lock order as report import and admission.
    with store.connect() as conn:
        targets._lock_environment(conn, project_id, environment_id)
        row = _row(conn, project_id, environment_id, target_id)
        if row is None:
            raise targets.TargetMissing("Lab request not found")
        now = targets._now(conn)
        if row["report_sha256"] is None and row["revoked_at"] is None:
            conn.execute("UPDATE target_read_policies SET revoked_at=%s WHERE id=%s",
                         (max(now, row["created_at"], row["approved_at"] or row["created_at"]), target_id))
        return _view(_row(conn, project_id, environment_id, target_id), now)


def next_request():
    # The host mutex is the exclusive provisioning claim; a policy alone
    # never authorizes a socket. The durable manifest is claimed by the broker.
    with store.connect() as conn:
        now = targets._now(conn)
        if conn.execute("""SELECT 1 FROM fixture_jobs WHERE status IN ('running','cancelling')
                           OR failure_code='lease_expired' LIMIT 1""").fetchone():
            return None
        if conn.execute(SELECT + """ WHERE p.origin=ANY(%s) AND s.id IS NOT NULL AND
                (s.closed_at IS NULL OR (s.close_reason='completed' AND r.session_id IS NULL AND p.revoked_at IS NULL))
                LIMIT 1""", (list(ORIGIN_VALUES),)).fetchone():
            return {"blocked": True}
        row = conn.execute(SELECT + """ WHERE p.origin=ANY(%s) AND p.revoked_at IS NULL
                    AND p.approved_at<=%s AND p.expires_at>%s AND s.id IS NULL
                    ORDER BY p.created_at,p.id LIMIT 1""", (list(ORIGIN_VALUES), now, now)).fetchone()
        return None if row is None else _view(row, now)


def main():
    try:
        args = sys.argv[1:]
        if args == ["pending"]:
            result = next_request()
        elif len(args) == 4 and args[0] in ("get", "revoke"):
            result = (get if args[0] == "get" else revoke)(*map(UUID, args[1:]))
        else:
            raise ValueError("Unknown lab dispatch operation")
        print(json.dumps(result, default=str))
    except Exception:
        print("Lab dispatch request rejected", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
