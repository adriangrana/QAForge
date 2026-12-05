"""Offline, immutable external read approval contract. Not an authorization store.

Only a trusted operator/control plane may construct or supply an approval.
Neither the API nor any worker accepts this record yet. No DNS or I/O here.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from uuid import UUID

from .target_scope import ProposedReadScope

VERSION = "external-read-approval-v1"
MAX_LIFETIME = timedelta(days=7)
MAX_REQUESTS = 100


def _utc(value: datetime) -> datetime:
    if type(value) is not datetime or value.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class ReadPolicy:
    project_id: UUID
    environment_id: UUID
    scope: ProposedReadScope
    max_requests: int

    def __post_init__(self):
        if (type(self.project_id) is not UUID or not self.project_id.int
                or type(self.environment_id) is not UUID or not self.environment_id.int
                or type(self.scope) is not ProposedReadScope
                or type(self.max_requests) is not int or not 1 <= self.max_requests <= MAX_REQUESTS):
            raise ValueError("Invalid read policy")

    @property
    def digest(self) -> str:
        payload = {"version": VERSION, "project": str(self.project_id),
                   "environment": str(self.environment_id), "origin": self.scope.origin,
                   "paths": sorted(self.scope.paths), "method": "GET",
                   "max_requests": self.max_requests}
        return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


@dataclass(frozen=True, slots=True)
class ReadApproval:
    approval_id: UUID
    policy: ReadPolicy
    approved_at: datetime
    expires_at: datetime

    def __post_init__(self):
        if type(self.approval_id) is not UUID or not self.approval_id.int or type(self.policy) is not ReadPolicy:
            raise ValueError("Invalid approval")
        start, end = _utc(self.approved_at), _utc(self.expires_at)
        if not timedelta(0) < end - start <= MAX_LIFETIME:
            raise ValueError("Invalid approval lifetime")
        object.__setattr__(self, "approved_at", start)
        object.__setattr__(self, "expires_at", end)


def permits(approval: ReadApproval | None, policy: ReadPolicy, url: str, method: str,
            *, now: datetime, revoked: bool, requests_used: int) -> bool:
    """Fail closed; caller must load approval/revocation from trusted storage.

    No durable counters or atomic request reservation here. The future gateway
    must reserve each attempt and recheck revocation/expiry at admission.
    """
    if (type(approval) is not ReadApproval or type(policy) is not ReadPolicy
            or revoked is not False or type(requests_used) is not int
            or not 0 <= requests_used < policy.max_requests):
        return False
    try:
        instant = _utc(now)
    except (ValueError, OverflowError):
        return False
    return (approval.policy.digest == policy.digest
            and approval.approved_at <= instant < approval.expires_at
            and policy.scope.matches(url, method))
