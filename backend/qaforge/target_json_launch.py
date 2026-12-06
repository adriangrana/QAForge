"""Canonical controlled JSON launch, separate from static browser authorization.

Only the trusted host may prepare/claim it. The fixture identity is not a
public target permission. No process or network is started by this module.
"""
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
import json
from uuid import UUID

from .api_json_contract import compile_contract
from .target_authorization import ReadPolicy
from .target_egress import EgressBinding
from .target_json_gateway import JsonProbePlan, observe_json
from .target_launch import MAX_PLAN_BYTES
from .target_scope import ProposedReadScope
from .target_session import SessionIntent, approved_policy, instant, start_deadline

VERSION = "controlled-json-launch-v1"


@dataclass(frozen=True, slots=True)
class JsonLaunchPlan:
    probe: JsonProbePlan
    prepared_at: datetime
    valid_until: datetime

    def __post_init__(self):
        if type(self.probe) is not JsonProbePlan:
            raise ValueError("Invalid JSON launch probe")
        start, end = instant(self.prepared_at), instant(self.valid_until)
        if not timedelta(0) < end-start <= timedelta(minutes=5):
            raise ValueError("Invalid JSON launch lifetime")
        object.__setattr__(self, "prepared_at", start)
        object.__setattr__(self, "valid_until", end)

    @property
    def intent(self):
        return self.probe.intent

    @property
    def paths(self):
        return tuple(path for path, _ in compile_contract(self.probe.contract)[1])

    @property
    def connector_plan(self):
        return replace(self.probe.connector_plan, json_binding_sha256=self.digest)

    def encode(self):
        i,b = self.intent,self.probe.binding
        payload = {"version": VERSION, "session_id": str(i.id), "project_id": str(i.project_id),
                   "environment_id": str(i.environment_id), "target_id": str(i.target_id),
                   "policy_sha256": i.policy_sha256, "egress_sha256": b.digest,
                   "origin": b.policy.scope.origin, "paths": sorted(b.policy.scope.paths),
                   "addresses": list(b.addresses), "policy_max_requests": b.policy.max_requests,
                   "max_requests": i.max_requests, "seconds": i.seconds,
                   "contract": self.probe.contract.decode("ascii"),
                   "contract_sha256": sha256(self.probe.contract).hexdigest(),
                   "prepared_at": self.prepared_at.isoformat(), "valid_until": self.valid_until.isoformat()}
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        if len(raw) > MAX_PLAN_BYTES:
            raise ValueError("JSON launch manifest too large")
        return raw

    @property
    def digest(self):
        return sha256(self.encode()).hexdigest()


def decode_json_plan(raw, expected_sha256):
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_PLAN_BYTES
            or type(expected_sha256) is not str or sha256(raw).hexdigest() != expected_sha256):
        raise ValueError("JSON launch manifest integrity mismatch")
    try:
        data = json.loads(raw)
        if type(data["paths"]) is not list or type(data["addresses"]) is not list:
            raise ValueError("Invalid JSON launch arrays")
        i = SessionIntent(UUID(data["session_id"]), UUID(data["project_id"]), UUID(data["environment_id"]),
                          UUID(data["target_id"]), data["policy_sha256"], data["max_requests"], data["seconds"])
        policy = ReadPolicy(i.project_id, i.environment_id,
                            ProposedReadScope(data["origin"], tuple(data["paths"])), data["policy_max_requests"])
        probe = JsonProbePlan(i, EgressBinding(i.target_id, policy, tuple(data["addresses"])),
                              data["contract"].encode("ascii"))
        plan = JsonLaunchPlan(probe, datetime.fromisoformat(data["prepared_at"]),
                              datetime.fromisoformat(data["valid_until"]))
        if plan.encode() != raw:
            raise ValueError("Noncanonical JSON launch manifest")
        return plan
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Invalid JSON launch manifest") from None


def prepare_json_plan(intent, target, environment, session, *, addresses, contract, confirmed, now):
    if confirmed is not True or session is not None:
        raise ValueError("Explicit review and fresh JSON approval required")
    approval = approved_policy(intent, target)
    now = instant(now)
    start_deadline(intent, target, environment, now)
    plan = JsonLaunchPlan(JsonProbePlan(intent, EgressBinding(intent.target_id, approval.policy, addresses), contract),
                          now, min(now + timedelta(minutes=5), approval.expires_at))
    verify_json_ready(plan, target, environment, session, now=now)
    return plan


def verify_json_ready(plan, target, environment, session, *, now):
    if type(plan) is not JsonLaunchPlan or session is not None:
        raise ValueError("Fresh JSON launch required")
    now = instant(now)
    approval = approved_policy(plan.intent, target)
    if (not plan.prepared_at <= now < plan.valid_until or plan.valid_until > approval.expires_at
            or plan.probe.binding.policy.digest != approval.policy.digest
            or len(plan.paths) > environment["max_states"]):
        raise ValueError("JSON launch expired or outside approved limits")
    start_deadline(plan.intent, target, environment, now)


def observe_contract(plan, *, expected_sha256, socket_path, deadline, reserve, still_valid):
    """Exactly one ordered observation per member, fail closed without partial report."""
    if type(plan) is not JsonLaunchPlan or plan.digest != expected_sha256:
        raise ValueError("Exact JSON launch required")
    items = []
    for path in plan.paths:
        items.append(observe_json(plan.probe, path, expected_plan_sha256=plan.probe.digest,
                                  manifest_sha256=plan.digest, socket_path=socket_path, deadline=deadline,
                                  reserve=reserve, still_valid=still_valid))
    counts = dict(Counter(item["outcome"] for item in items))
    return {"schema": "controlled-json-batch-v1", "source_kind": "controlled_tls_fixture",
            "session_id": str(plan.intent.id), "launch_manifest_sha256": plan.digest,
            "contract_sha256": sha256(plan.probe.contract).hexdigest(), "items": items,
            "counts": counts, "complete": True, "all_matched": counts.get("matched", 0) == len(items)}
