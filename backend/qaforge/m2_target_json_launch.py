"""Trusted controlled JSON preflight/claim; no public API or launcher."""
from . import m1_store as store
from . import m2_target_sessions as sessions
from .target_json_launch import decode_json_plan, prepare_json_plan, verify_json_ready
from .m2_target_launch import _check_session_identity


def prepare_manifest(intent, *, addresses, contract, confirmed):
    with store.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716395)")
        env, target, row = sessions._lock(conn, intent)
        _check_session_identity(conn, intent)
        return prepare_json_plan(intent, target, env, row, addresses=addresses,
                                 contract=contract, confirmed=confirmed, now=sessions._now(conn))


def check_manifest(raw, expected_sha256):
    plan = decode_json_plan(raw, expected_sha256)
    with store.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716395)")
        env, target, row = sessions._lock(conn, plan.intent)
        _check_session_identity(conn, plan.intent)
        verify_json_ready(plan, target, env, row, now=sessions._now(conn))
    return plan


def claim_manifest(raw, expected_sha256):
    plan = decode_json_plan(raw, expected_sha256)
    return plan, sessions.open_fresh_json_launch(plan)


def recover_manifest(raw, expected_sha256, *, cleanup_verified):
    """Trusted recovery only; no renewal, relaunch or new admission."""
    plan=decode_json_plan(raw,expected_sha256)
    return sessions.recover_expired(plan.intent,cleanup_verified=cleanup_verified,
                                    expected_manifest_sha256=plan.digest)
