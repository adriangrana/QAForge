"""Pure trusted session binding. No database, I/O or external execution."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from uuid import UUID

from .target_authorization import ReadApproval, permits
from .target_configuration import proposal


class SessionDenied(ValueError):
    pass


def instant(value):
    if type(value) is not datetime or value.utcoffset() is None:
        raise SessionDenied("Invalid session time")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class SessionIntent:
    id: UUID
    project_id: UUID
    environment_id: UUID
    target_id: UUID
    policy_sha256: str
    max_requests: int
    seconds: int

    def __post_init__(self):
        if (any(type(v) is not UUID or not v.int for v in
                (self.id, self.project_id, self.environment_id, self.target_id))
                or type(self.policy_sha256) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", self.policy_sha256)
                or type(self.max_requests) is not int or not 1 <= self.max_requests <= 100
                or type(self.seconds) is not int or not 1 <= self.seconds <= 45):
            raise SessionDenied("Invalid session intent")


def approved_policy(intent, target):
    """Reconstruct trusted approval, validating the exact stored identity/digest."""
    if (type(intent) is not SessionIntent or target["id"] != intent.target_id
            or target["project_id"] != intent.project_id
            or target["environment_id"] != intent.environment_id
            or target["policy_sha256"] != intent.policy_sha256):
        raise SessionDenied("Approval identity mismatch")
    policy, hours = proposal(target["project_id"], target["environment_id"], target["origin"],
                             target["paths"], target["max_requests"], target["validity_hours"])
    if (policy.digest != intent.policy_sha256 or intent.max_requests > policy.max_requests
            or target["approved_at"] is None or target["expires_at"] is None):
        raise SessionDenied("Approval invalid")
    approval = ReadApproval(intent.target_id, policy, target["approved_at"], target["expires_at"])
    if approval.expires_at - approval.approved_at != timedelta(hours=hours):
        raise SessionDenied("Approval lifetime mismatch")
    return approval


def start_deadline(intent, target, environment, now):
    approval = approved_policy(intent, target)
    now = instant(now)
    if (environment["id"] != intent.environment_id or environment["project_id"] != intent.project_id
            or intent.max_requests > environment["max_requests"] or intent.seconds > environment["seconds"]
            or target["revoked_at"] is not None or not approval.approved_at <= now < approval.expires_at):
        raise SessionDenied("Session not authorized")
    return min(now + timedelta(seconds=intent.seconds), approval.expires_at)


def can_admit(intent, target, environment, session, url, method, *, now):
    """Check before reserving; the trusted store must serialize and commit the slot."""
    try:
        approval = approved_policy(intent, target)
        now = instant(now)
        if any(session[k] != getattr(intent, k) for k in (
                "id", "project_id", "environment_id", "target_id", "policy_sha256", "max_requests", "seconds")):
            return False
        created = instant(session["created_at"])
        deadline = instant(session["deadline_at"])
        used = session["requests_used"]
        if (deadline != min(created + timedelta(seconds=intent.seconds), approval.expires_at)
                or not approval.approved_at <= created <= now < deadline
                or session["closed_at"] is not None or session["close_reason"] is not None
                or type(used) is not int or not 0 <= used < intent.max_requests
                or environment["id"] != intent.environment_id or environment["project_id"] != intent.project_id
                or intent.max_requests > environment["max_requests"] or intent.seconds > environment["seconds"]):
            return False
        return permits(approval, approval.policy, url, method, now=now,
                       revoked=target["revoked_at"] is not None, requests_used=used)
    except (ValueError, KeyError, TypeError, OverflowError):
        return False
