"""Minimized terminal receipt from the exact durable static launch row.

No database or networking here. A receipt is not a permission token, proof
of host cleanup, or authority to import observations. The trusted caller
must read the actual row under the existing session lock.
"""
from dataclasses import asdict

from .target_launch import LaunchPlan
from .target_session import SessionDenied, instant


def static_bound(plan, row):
    return (type(plan) is LaunchPlan and type(row) is dict
            and all(row.get(key) == value for key, value in asdict(plan.intent).items())
            and row.get("launch_manifest_sha256") == plan.digest)


def terminal_receipt(plan, row):
    if not static_bound(plan, row):
        raise SessionDenied("Static manifest session mismatch")
    used = row.get("requests_used")
    reason = row.get("close_reason")
    if (type(used) is not int or not 0 <= used <= plan.intent.max_requests
            or type(reason) is not str or reason not in ("completed", "cancelled", "failed")):
        raise SessionDenied("Invalid static terminal accounting")
    created = instant(row.get("created_at"))
    deadline = instant(row.get("deadline_at"))
    closed = instant(row.get("closed_at"))
    if not 0 < (deadline - created).total_seconds() <= plan.intent.seconds or closed < created:
        raise SessionDenied("Invalid static terminal times")
    return {"schema": "qaforge-static-broker-receipt-v1",
            "session_id": str(plan.intent.id), "manifest_sha256": plan.digest,
            "requests_used": used, "close_reason": reason}
