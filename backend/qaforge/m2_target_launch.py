"""Trusted local preflight and atomic claim. No HTTP API or public network.

Manifest and independently reviewed digest travel through the trusted host only.
The launcher must use the exact same decoded plan for every process, and
provision its kernel boundary before a connector can start.
"""
from . import m1_store as store
from . import m2_target_sessions as sessions
from .target_launch import decode_plan, prepare_plan, verify_ready


def _check_session_identity(conn, intent):
    if conn.execute("SELECT id FROM target_read_sessions WHERE id=%s", (intent.id,)).fetchone():
        raise ValueError("Session identity already used")


def prepare_manifest(intent, *, addresses, start_path, max_pages, confirmed):
    with store.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716395)")
        env, target, row = sessions._lock(conn, intent)
        _check_session_identity(conn, intent)
        return prepare_plan(intent, target, env, row, addresses=addresses,
                            start_path=start_path, max_pages=max_pages, confirmed=confirmed,
                            now=sessions._now(conn))


def check_manifest(raw, expected_sha256):
    plan = decode_plan(raw, expected_sha256)
    with store.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716395)")
        env, target, row = sessions._lock(conn, plan.intent)
        _check_session_identity(conn, plan.intent)
        verify_ready(plan, target, env, row, now=sessions._now(conn))
    return plan


def claim_manifest(raw, expected_sha256):
    """Claim only at supervised launch; validate and insert under same locks."""
    plan = decode_plan(raw, expected_sha256)
    return plan, sessions.open_fresh_launch(plan)
