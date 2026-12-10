"""Trusted PostgreSQL session ledger. No public API, job queue or socket access."""
from dataclasses import asdict

from . import m1_store as store
from .target_session import SessionDenied, SessionIntent, can_admit, start_deadline

CLOSE_REASONS = {"completed", "failed", "cancelled"}


def _now(conn):
    return conn.execute("SELECT clock_timestamp() AS now").fetchone()["now"]


def _lock(conn, intent):
    if type(intent) is not SessionIntent:
        raise SessionDenied("Invalid session intent")
    # Same lock order as approval/revocation: environment, then target, then session.
    env = conn.execute(
        """SELECT id,project_id,max_requests,seconds,max_states FROM fixture_environments
           WHERE project_id=%s AND id=%s FOR UPDATE""",
        (intent.project_id, intent.environment_id)).fetchone()
    if env is None:
        raise SessionDenied("Session environment missing")
    target = conn.execute(
        """SELECT * FROM target_read_policies
           WHERE id=%s AND project_id=%s AND environment_id=%s AND policy_sha256=%s FOR UPDATE""",
        (intent.target_id, intent.project_id, intent.environment_id, intent.policy_sha256)).fetchone()
    if target is None:
        raise SessionDenied("Session approval missing")
    row = conn.execute("SELECT * FROM target_read_sessions WHERE target_id=%s FOR UPDATE",
                       (intent.target_id,)).fetchone()
    if row is not None and any(row[key] != value for key, value in asdict(intent).items()):
        raise SessionDenied("Approval already bound to another session or intent")
    return env, target, row


def open_session(intent: SessionIntent) -> dict:
    """One durable session per approval. Retrying never renews time or budget."""
    return _open(intent, fresh=False)


def open_fresh_session(intent: SessionIntent) -> dict:
    """Claim a session for one supervised process; never restart an old claim."""
    return _open(intent, fresh=True)


def open_fresh_launch(plan) -> dict:
    """Trusted manifest claim; cannot reuse an existing session."""
    from .target_launch import LaunchPlan
    if type(plan) is not LaunchPlan:
        raise SessionDenied("Invalid launch manifest")
    return _open(plan.intent, fresh=True, launch_plan=plan)


def open_fresh_json_launch(plan) -> dict:
    from .target_json_launch import JsonLaunchPlan
    if type(plan) is not JsonLaunchPlan:
        raise SessionDenied("Invalid JSON launch manifest")
    return _open(plan.intent, fresh=True, launch_plan=plan)


def _open(intent: SessionIntent, *, fresh: bool, launch_plan=None) -> dict:
    with store.connect() as conn:
        # Serialize new session IDs across different target rows.
        conn.execute("SELECT pg_advisory_xact_lock(716395)")
        env, target, row = _lock(conn, intent)
        if row is not None:
            if fresh:
                raise SessionDenied("Session already claimed")
            return row
        if conn.execute("SELECT id FROM target_read_sessions WHERE id=%s", (intent.id,)).fetchone():
            raise SessionDenied("Session ID already used")
        now = _now(conn)
        if launch_plan is not None:
            from .target_launch import LaunchPlan, verify_ready
            from .target_json_launch import JsonLaunchPlan, verify_json_ready
            if type(launch_plan) is LaunchPlan:
                verify_ready(launch_plan, target, env, row, now=now)
            elif type(launch_plan) is JsonLaunchPlan:
                verify_json_ready(launch_plan, target, env, row, now=now)
            else:
                raise SessionDenied("Invalid launch manifest type")
        deadline = start_deadline(intent, target, env, now)
        if launch_plan is not None:
            return conn.execute(
                """INSERT INTO target_read_sessions
                   (id,project_id,environment_id,target_id,policy_sha256,max_requests,seconds,created_at,deadline_at,launch_manifest_sha256)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                (intent.id, intent.project_id, intent.environment_id, intent.target_id,
                 intent.policy_sha256, intent.max_requests, intent.seconds, now, deadline, launch_plan.digest)).fetchone()
        # Legacy fixture import/control path; never considered manifest-bound.
        return conn.execute(
            """INSERT INTO target_read_sessions
               (id,project_id,environment_id,target_id,policy_sha256,max_requests,seconds,created_at,deadline_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (intent.id, intent.project_id, intent.environment_id, intent.target_id,
             intent.policy_sha256, intent.max_requests, intent.seconds, now, deadline)).fetchone()


def reserve(intent: SessionIntent, url: str, method: str) -> int:
    """Commit a fresh attempt before any resolver/dial. No refund on failure.

    The returned ordinal is accounting evidence, not a transferable capability.
    The trusted caller must not retry a dial using an existing ordinal.
    """
    with store.connect() as conn:
        env, target, row = _lock(conn, intent)
        if row is None or not can_admit(intent, target, env, row, url, method, now=_now(conn)):
            raise SessionDenied("Session request denied")
        result = conn.execute(
            """UPDATE target_read_sessions SET requests_used=requests_used+1
               WHERE id=%s RETURNING requests_used""", (intent.id,)).fetchone()
        return result["requests_used"]


def reserve_static(plan, url, method):
    """Commit a slot only for the exact claimed static launch manifest."""
    from .target_launch import LaunchPlan
    from .target_broker_receipt import static_bound
    if type(plan) is not LaunchPlan:
        raise SessionDenied("Invalid static reservation plan")
    intent = plan.intent
    with store.connect() as conn:
        env, target, row = _lock(conn, intent)
        if not static_bound(plan, row) or not can_admit(intent, target, env, row, url, method, now=_now(conn)):
            raise SessionDenied("Static manifest request denied")
        return conn.execute(
            "UPDATE target_read_sessions SET requests_used=requests_used+1 WHERE id=%s RETURNING requests_used",
            (intent.id,)).fetchone()["requests_used"]


def still_valid_static(plan, ordinal, url, method):
    """Release only the current committed ordinal for the exact static plan."""
    from .target_launch import LaunchPlan
    from .target_broker_receipt import static_bound
    if type(plan) is not LaunchPlan or type(ordinal) is not int or not 1 <= ordinal <= plan.intent.max_requests:
        return False
    try:
        with store.connect() as conn:
            env, target, row = _lock(conn, plan.intent)
            return (static_bound(plan, row) and ordinal == row["requests_used"]
                    and can_admit(plan.intent, target, env, {**row, "requests_used": ordinal-1},
                                  url, method, now=_now(conn)))
    except SessionDenied:
        return False


def read_static_receipt(plan):
    """Read an existing terminal manifest session; never creates a claim."""
    from .target_launch import LaunchPlan
    from .target_broker_receipt import terminal_receipt
    if type(plan) is not LaunchPlan:
        raise SessionDenied("Invalid static receipt plan")
    with store.connect() as conn:
        _, _, row = _lock(conn, plan.intent)
        return terminal_receipt(plan, row)


def _json_bound(plan, row):
    from .target_json_launch import JsonLaunchPlan
    return (type(plan) is JsonLaunchPlan and row is not None
            and row.get("launch_manifest_sha256") == plan.digest)


def reserve_json(plan, url, method):
    """Exact manifest and next ordered contract path; transaction commits first."""
    from .target_json_launch import JsonLaunchPlan
    if type(plan) is not JsonLaunchPlan:
        raise SessionDenied("Invalid JSON reservation plan")
    intent = plan.intent
    with store.connect() as conn:
        env, target, row = _lock(conn, intent)
        if not _json_bound(plan, row) or not can_admit(intent, target, env, row, url, method, now=_now(conn)):
            raise SessionDenied("JSON session request denied")
        index = row["requests_used"]
        if index >= len(plan.paths) or url != plan.probe.binding.policy.scope.origin + plan.paths[index]:
            raise SessionDenied("JSON request outside ordered contract")
        return conn.execute(
            "UPDATE target_read_sessions SET requests_used=requests_used+1 WHERE id=%s RETURNING requests_used",
            (intent.id,)).fetchone()["requests_used"]


def still_valid_json(plan, ordinal, url, method):
    """Only the currently reserved exact member may be released."""
    from .target_json_launch import JsonLaunchPlan
    if type(plan) is not JsonLaunchPlan or type(ordinal) is not int or not 1 <= ordinal <= len(plan.paths):
        return False
    if url != plan.probe.binding.policy.scope.origin + plan.paths[ordinal-1]:
        return False
    try:
        with store.connect() as conn:
            env, target, row = _lock(conn, plan.intent)
            return (_json_bound(plan, row) and ordinal == row["requests_used"]
                    and can_admit(plan.intent, target, env, {**row, "requests_used": ordinal-1},
                                  url, method, now=_now(conn)))
    except SessionDenied:
        return False


def still_valid(intent: SessionIntent, ordinal: int, url: str, method: str) -> bool:
    """Liveness recheck after resolution; not a new reservation or permission token."""
    try:
        with store.connect() as conn:
            env, target, row = _lock(conn, intent)
            if row is None or type(ordinal) is not int or not 1 <= ordinal <= row["requests_used"]:
                return False
            # The last reserved slot remains eligible for this liveness check.
            return can_admit(intent, target, env, {**row, "requests_used": ordinal-1},
                             url, method, now=_now(conn))
    except SessionDenied:
        return False


def close(intent: SessionIntent, reason: str) -> dict:
    """Terminal marker; never renew or reclaim consumed attempts."""
    if type(reason) is not str or reason not in CLOSE_REASONS:
        raise SessionDenied("Invalid close reason")
    with store.connect() as conn:
        _, _, row = _lock(conn, intent)
        if row is None:
            raise SessionDenied("Session missing")
        if row["closed_at"] is not None:
            if row["close_reason"] != reason:
                raise SessionDenied("Session already closed")
            return row
        now = max(_now(conn), row["created_at"])
        return conn.execute(
            "UPDATE target_read_sessions SET closed_at=%s,close_reason=%s WHERE id=%s RETURNING *",
            (now, reason, intent.id)).fetchone()


def recover_expired(intent: SessionIntent, *, cleanup_verified: bool, expected_manifest_sha256: str) -> dict:
    """Trusted host acknowledgement after exact container absence was verified.

    Expiry denies further admission independently. Recovery never creates a
    missing session, refunds attempts, reopens it or rewrites a terminal success
    or cancellation. The trusted caller, not this DB function, verifies Docker.
    """
    if cleanup_verified is not True:
        raise SessionDenied("Verified host cleanup required")
    with store.connect() as conn:
        _, _, row = _lock(conn, intent)
        if (row is None or row.get("launch_manifest_sha256") is None
                or row["launch_manifest_sha256"] != expected_manifest_sha256):
            raise SessionDenied("Manifest-bound session missing or mismatched")
        now = _now(conn)
        if now < row["deadline_at"]:
            raise SessionDenied("Session has not expired")
        if row["closed_at"] is not None:
            if row["close_reason"] != "failed":
                raise SessionDenied("Terminal outcome cannot be changed")
            return row
        return conn.execute(
            "UPDATE target_read_sessions SET closed_at=%s,close_reason='failed' WHERE id=%s RETURNING *",
            (now, intent.id)).fetchone()
