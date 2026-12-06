"""Trusted launch manifest, independent of Docker and database I/O.

A manifest is not a permission token. The expected digest must come from the
trusted operator/host. Recheck the live approval and fresh session atomically
at launch; a preflight check does not reserve anything or start a process.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
from uuid import UUID

from .target_authorization import ReadPolicy
from .target_egress import EgressBinding
from .target_scope import ProposedReadScope
from .target_session import SessionIntent, approved_policy, instant, start_deadline

MAX_PLAN_BYTES = 65536
VERSION = "static-launch-v1"


@dataclass(frozen=True, slots=True)
class LaunchPlan:
    intent: SessionIntent
    binding: EgressBinding
    start_path: str
    max_pages: int
    prepared_at: datetime
    valid_until: datetime

    def __post_init__(self):
        i, b = self.intent, self.binding
        if (type(i) is not SessionIntent or type(b) is not EgressBinding
                or i.target_id != b.target_id or i.project_id != b.policy.project_id
                or i.environment_id != b.policy.environment_id or i.policy_sha256 != b.policy.digest
                or i.max_requests > b.policy.max_requests or type(self.start_path) is not str
                or self.start_path not in b.policy.scope.paths or type(self.max_pages) is not int
                or not 1 <= self.max_pages <= min(i.max_requests, 10)):
            raise ValueError("Invalid launch binding or budget")
        start, end = instant(self.prepared_at), instant(self.valid_until)
        if not timedelta(0) < end-start <= timedelta(minutes=5):
            raise ValueError("Invalid launch plan lifetime")
        object.__setattr__(self, "prepared_at", start)
        object.__setattr__(self, "valid_until", end)

    def encode(self):
        i, b = self.intent, self.binding
        payload = {"version": VERSION, "session_id": str(i.id), "project_id": str(i.project_id),
                   "environment_id": str(i.environment_id), "target_id": str(i.target_id),
                   "policy_sha256": i.policy_sha256, "egress_sha256": b.digest,
                   "origin": b.policy.scope.origin, "paths": sorted(b.policy.scope.paths),
                   "addresses": list(b.addresses), "policy_max_requests": b.policy.max_requests,
                   "max_requests": i.max_requests, "seconds": i.seconds, "start_path": self.start_path,
                   "max_pages": self.max_pages, "prepared_at": self.prepared_at.isoformat(),
                   "valid_until": self.valid_until.isoformat()}
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        if len(raw) > MAX_PLAN_BYTES:
            raise ValueError("Launch manifest too large")
        return raw

    @property
    def digest(self):
        return sha256(self.encode()).hexdigest()


def decode_plan(raw, expected_sha256):
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_PLAN_BYTES
            or type(expected_sha256) is not str or sha256(raw).hexdigest() != expected_sha256):
        raise ValueError("Launch manifest integrity mismatch")
    try:
        data = json.loads(raw)
        intent = SessionIntent(UUID(data["session_id"]), UUID(data["project_id"]), UUID(data["environment_id"]),
                               UUID(data["target_id"]), data["policy_sha256"], data["max_requests"], data["seconds"])
        if type(data["paths"]) is not list or type(data["addresses"]) is not list:
            raise ValueError("Invalid manifest arrays")
        policy = ReadPolicy(intent.project_id, intent.environment_id,
                            ProposedReadScope(data["origin"], tuple(data["paths"])), data["policy_max_requests"])
        plan = LaunchPlan(intent, EgressBinding(intent.target_id, policy, tuple(data["addresses"])),
                          data["start_path"], data["max_pages"], datetime.fromisoformat(data["prepared_at"]),
                          datetime.fromisoformat(data["valid_until"]))
        if plan.encode() != raw:
            raise ValueError("Noncanonical manifest")
        return plan
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Invalid launch manifest") from None


def prepare_plan(intent, target, environment, session, *, addresses, start_path, max_pages, confirmed, now):
    if confirmed is not True or session is not None:
        raise ValueError("Explicit destination review and fresh approval required")
    approval = approved_policy(intent, target)
    now = instant(now)
    start_deadline(intent, target, environment, now)
    plan = LaunchPlan(intent, EgressBinding(intent.target_id, approval.policy, addresses), start_path, max_pages,
                      now, min(now + timedelta(minutes=5), approval.expires_at))
    verify_ready(plan, target, environment, session, now=now)
    return plan


def verify_ready(plan, target, environment, session, *, now):
    if type(plan) is not LaunchPlan or session is not None:
        raise ValueError("Fresh launch required")
    now = instant(now)
    approval = approved_policy(plan.intent, target)
    if (not plan.prepared_at <= now < plan.valid_until or plan.valid_until > approval.expires_at
            or plan.binding.policy.digest != approval.policy.digest
            or plan.max_pages > environment["max_states"]):
        raise ValueError("Launch manifest expired or outside approved limits")
    start_deadline(plan.intent, target, environment, now)
