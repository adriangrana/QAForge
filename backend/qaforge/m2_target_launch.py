"""Trusted local preflight, atomic claim and expired-session recovery. No HTTP API or public network.

Manifest and independently reviewed digest travel through the trusted host only.
The launcher must use the exact same decoded plan for every process, and
provision its kernel boundary before a connector can start.
"""
import json
import sys
from uuid import UUID

from . import m1_store as store
from . import m2_target_sessions as sessions
from .target_launch import MAX_PLAN_BYTES, decode_plan, prepare_plan, verify_ready
from .target_session import SessionIntent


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



def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest request field")
        result[key] = value
    return result


def _uuid(value):
    parsed = UUID(value)
    if str(parsed) != value:
        raise ValueError("Canonical UUID required")
    return parsed


def prepare_request(raw):
    """Trusted host JSON request, never read from an HTTP/browser endpoint."""
    data = json.loads(raw, object_pairs_hook=_unique_pairs)
    fields = {"session_id", "project_id", "environment_id", "target_id", "policy_sha256",
              "max_requests", "seconds", "addresses", "start_path", "max_pages", "confirmed"}
    if type(data) is not dict or set(data) != fields or type(data["addresses"]) is not list:
        raise ValueError("Invalid launch preparation request")
    intent = SessionIntent(_uuid(data["session_id"]), _uuid(data["project_id"]),
                           _uuid(data["environment_id"]), _uuid(data["target_id"]),
                           data["policy_sha256"], data["max_requests"], data["seconds"])
    return prepare_manifest(intent, addresses=tuple(data["addresses"]), start_path=data["start_path"],
                            max_pages=data["max_pages"], confirmed=data["confirmed"])


def main():
    """Trusted prepare/check/receipt/recovery; never starts or claims an external run."""
    try:
        # Permit a single terminal newline introduced by a trusted host pipe.
        raw = sys.stdin.buffer.read(MAX_PLAN_BYTES + 3)
        if raw.endswith(b"\r\n"):
            raw = raw[:-2]
        elif raw.endswith(b"\n"):
            raw = raw[:-1]
        if not 1 <= len(raw) <= MAX_PLAN_BYTES:
            raise ValueError("Invalid launch request size")
        args = sys.argv[1:]
        if args == ["prepare"]:
            plan = prepare_request(raw)
            sys.stdout.buffer.write(plan.encode() + b"\n" + plan.digest.encode("ascii") + b"\n")
        elif len(args) == 2 and args[0] == "check":
            check_manifest(raw, args[1])
            print("Manifest ready (preflight only; external execution disabled)")
        elif len(args) == 2 and args[0] == "review-provisioning":
            from .target_provisioning import provisioning_review
            check_manifest(raw, args[1])
            print(provisioning_review(raw, args[1]))
        elif len(args) == 2 and args[0] == "receipt":
            plan = decode_plan(raw, args[1])
            receipt = sessions.read_static_receipt(plan)
            print(json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
        elif len(args) == 3 and args[0] == "recover-expired" and args[2] == "cleanup-verified":
            plan = decode_plan(raw, args[1])
            sessions.recover_expired(plan.intent, cleanup_verified=True, expected_manifest_sha256=plan.digest)
            print("Expired session marked failed after trusted cleanup acknowledgement")
        else:
            raise ValueError("Unsupported launch operation")
    except Exception:
        # No DB connection strings, raw inputs or arbitrary exception details.
        print("Launch preparation or preflight denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
