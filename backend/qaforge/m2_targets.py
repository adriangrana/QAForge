"""Trusted local operator target proposals; never used by jobs or networking."""
from uuid import UUID

from . import m1_store as store
from .target_configuration import proposal, present
from .lab_profile import ORIGINS, profile_for

MAX_PROPOSALS = 20


class TargetConflict(ValueError):
    pass


class TargetMissing(ValueError):
    pass


def _lock_environment(conn, project_id, environment_id):
    row = conn.execute(
        "SELECT id,max_requests FROM fixture_environments WHERE project_id=%s AND id=%s FOR UPDATE",
        (project_id, environment_id)).fetchone()
    if row is None:
        raise TargetMissing("Environment not found")
    return row


def _now(conn):
    return conn.execute("SELECT clock_timestamp() AS now").fetchone()["now"]


def list_targets(project_id: UUID, environment_id: UUID):
    with store.connect() as conn:
        _lock_environment(conn, project_id, environment_id)
        now = _now(conn)
        return [present(row, now) for row in conn.execute(
            """SELECT * FROM target_read_policies WHERE project_id=%s AND environment_id=%s AND NOT (origin=ANY(%s))
               ORDER BY created_at DESC,id DESC""", (project_id, environment_id, list(ORIGINS.values()))).fetchall()]


def create(project_id, environment_id, target_id, origin, paths, max_requests, validity_hours):
    if profile_for(origin) is not None:
        raise ValueError("Reserved lab identity; use explicit lab launch")
    policy, hours = proposal(project_id, environment_id, origin, paths, max_requests, validity_hours)
    if type(target_id) is not UUID or not target_id.int:
        raise ValueError("Invalid target key")
    with store.connect() as conn:
        # Serialize global idempotency identities across environments.
        conn.execute("SELECT pg_advisory_xact_lock(716394)")
        environment = _lock_environment(conn, project_id, environment_id)
        if max_requests > environment["max_requests"]:
            raise ValueError("Target request limit exceeds environment limit")
        old = conn.execute("SELECT * FROM target_read_policies WHERE id=%s", (target_id,)).fetchone()
        if old is not None:
            if (old["project_id"] != project_id or old["environment_id"] != environment_id
                    or old["policy_sha256"] != policy.digest or old["validity_hours"] != hours):
                raise TargetConflict("Target key already used with different configuration")
            return present(old, _now(conn))
        count = conn.execute(
            "SELECT count(*) AS n FROM target_read_policies WHERE project_id=%s AND environment_id=%s",
            (project_id, environment_id)).fetchone()["n"]
        if count >= MAX_PROPOSALS:
            raise TargetConflict("Target proposal limit reached")
        row = conn.execute(
            """INSERT INTO target_read_policies
               (id,project_id,environment_id,origin,paths,max_requests,validity_hours,policy_sha256)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (target_id, project_id, environment_id, origin, sorted(policy.scope.paths),
             max_requests, hours, policy.digest)).fetchone()
        return present(row, _now(conn))


def change(project_id, environment_id, target_id, digest, *, approve: bool):
    with store.connect() as conn:
        _lock_environment(conn, project_id, environment_id)
        row = conn.execute(
            """SELECT * FROM target_read_policies WHERE project_id=%s AND environment_id=%s
               AND id=%s FOR UPDATE""", (project_id, environment_id, target_id)).fetchone()
        if row is None or profile_for(row["origin"]) is not None:
            raise TargetMissing("Target not found")
        now = _now(conn)
        view = present(row, now)
        if digest != row["policy_sha256"]:
            raise TargetConflict("Target policy changed")
        if approve:
            if view["status"] not in {"draft", "approved"}:
                raise TargetConflict("Create a new proposal for a fresh approval")
            if view["status"] == "approved":
                return view  # Retry never extends the original expiry.
            row = conn.execute(
                """UPDATE target_read_policies SET approved_at=%s,
                   expires_at=%s::timestamptz + validity_hours * interval '1 hour' WHERE id=%s RETURNING *""",
                (now, now, target_id)).fetchone()
        else:
            if view["status"] == "revoked":
                return view
            row = conn.execute(
                "UPDATE target_read_policies SET revoked_at=%s WHERE id=%s RETURNING *",
                (max(now, row["created_at"], row["approved_at"] or row["created_at"]), target_id)).fetchone()
        return present(row, now)
