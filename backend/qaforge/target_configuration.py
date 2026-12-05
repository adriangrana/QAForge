"""Pure model for stored read-policy proposals. Never grants execution."""
from datetime import datetime
from uuid import UUID

from .target_authorization import ReadPolicy
from .target_scope import ProposedReadScope


def proposal(project_id: UUID, environment_id: UUID, origin: str, paths: list[str],
             max_requests: int, validity_hours: int) -> tuple[ReadPolicy, int]:
    if type(paths) is not list or type(validity_hours) is not int or not 1 <= validity_hours <= 168:
        raise ValueError("Invalid target configuration")
    return ReadPolicy(project_id, environment_id, ProposedReadScope(origin, tuple(paths)), max_requests), validity_hours


def status(row: dict, now: datetime) -> str:
    if row["revoked_at"] is not None:
        return "revoked"
    if row["approved_at"] is None:
        return "draft"
    if now < row["approved_at"]:
        return "not_yet_valid"
    if now >= row["expires_at"]:
        return "expired"
    return "approved"


def present(row: dict, now: datetime) -> dict:
    policy, hours = proposal(row["project_id"], row["environment_id"], row["origin"],
                             row["paths"], row["max_requests"], row["validity_hours"])
    if policy.digest != row["policy_sha256"]:
        raise ValueError("Stored target policy integrity mismatch")
    return {**row, "paths": sorted(policy.scope.paths), "status": status(row, now),
            "execution_enabled": False}
