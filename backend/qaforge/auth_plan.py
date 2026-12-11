"""Canonical non-secret plan for a fixed synthetic auth journey.

Not a permission token. A trusted host prepares it against the current
environment and selects the exact digest.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from uuid import UUID

from .budgets import normalize, DEFAULTS

SCHEMA = "qaforge-auth-plan-v1"
MAX_BYTES = 2048
READ_SCOPE = "http-demo-v1"
FORM_SCOPE = "http-demo-form-v1"
PROFILES = {"fixture:reader": ("reader", 8, 12),
            "fixture:editor": ("editor", 10, 14)}


@dataclass(frozen=True, slots=True)
class AuthPlan:
    project_id: UUID
    environment_id: UUID
    scope_version: str
    identity_ref: str
    seconds: int

    def __post_init__(self):
        if (any(type(v) is not UUID or not v.int for v in (self.project_id, self.environment_id))
                or type(self.scope_version) is not str or self.scope_version not in (READ_SCOPE, FORM_SCOPE)
                or type(self.identity_ref) is not str or self.identity_ref not in PROFILES
                or (self.identity_ref == "fixture:editor" and self.scope_version != FORM_SCOPE)
                or type(self.seconds) is not int or not 1 <= self.seconds <= 30):
            raise ValueError("Invalid synthetic authentication plan")

    @property
    def profile(self):
        return PROFILES[self.identity_ref][0]

    @property
    def requests(self):
        return PROFILES[self.identity_ref][1]

    @property
    def actions(self):
        return PROFILES[self.identity_ref][2]

    def encode(self):
        return json.dumps({"schema": SCHEMA, "project_id": str(self.project_id),
                           "environment_id": str(self.environment_id), "scope_version": self.scope_version,
                           "identity_ref": self.identity_ref, "seconds": self.seconds},
                          sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")

    @property
    def digest(self):
        return sha256(self.encode()).hexdigest()


def prepare_auth_plan(project_id, environment_id, row, identity_ref, *, confirmed):
    if (confirmed is not True or type(row) is not dict
            or row.get("project_id") != project_id or row.get("id") != environment_id):
        raise ValueError("Explicit scoped fixture confirmation required")
    budget = normalize({key: row.get(key) for key in DEFAULTS})
    plan = AuthPlan(project_id, environment_id, row.get("scope_version"), identity_ref,
                    min(30, budget["seconds"]))
    if plan.requests > budget["max_requests"] or plan.actions > budget["max_actions"]:
        raise ValueError("Environment budget cannot support authentication journey")
    return plan


def decode_auth_plan(raw, digest, project_id, environment_id):
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES
            or type(digest) is not str or sha256(raw).hexdigest() != digest):
        raise ValueError("Authentication plan integrity mismatch")
    try:
        data = json.loads(raw)
        plan = AuthPlan(UUID(data["project_id"]), UUID(data["environment_id"]),
                        data["scope_version"], data["identity_ref"], data["seconds"])
        if (plan.encode() != raw or plan.project_id != project_id
                or plan.environment_id != environment_id):
            raise ValueError("Authentication plan scope mismatch")
        return plan
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
        raise ValueError("Invalid authentication plan") from None
