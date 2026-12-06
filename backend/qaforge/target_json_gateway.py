"""Controlled JSON transport composition; not a durable launcher.

This prototype accepts only the disposable TLS fixture identity. It has no
CLI, API route, DB claim path or browser exposure. The caller must provision
independent OS egress isolation and whole-session supervision. The static
launch manifest is not a JSON launch authorization.
"""
from dataclasses import dataclass, replace
from hashlib import sha256
import json

from .api_json_contract import compile_contract, assess
from .api_json_saved import canonical_contract
from .target_bridge import _remaining
from .target_connector import ConnectorPlan, JsonDocument, request_pinned
from .target_egress import EgressBinding, EgressDenied
from .target_gateway import PinnedRequest
from .target_session import SessionIntent
from .target_session_read import read_durable
from .target_transport import ReadResponse

FIXTURE_ORIGIN = "https://example.com"
FIXTURE_ADDRESSES = ("1.1.1.1",)


@dataclass(frozen=True, slots=True)
class JsonProbePlan:
    intent: SessionIntent
    binding: EgressBinding
    contract: bytes

    def __post_init__(self):
        i, b = self.intent, self.binding
        if type(i) is not SessionIntent or type(b) is not EgressBinding:
            raise EgressDenied("Invalid JSON probe identity")
        canonical, _, count = canonical_contract(self.contract)
        _, operations = compile_contract(canonical)
        paths = tuple(path for path, _ in operations)
        if (canonical != self.contract or b.policy.scope.origin != FIXTURE_ORIGIN
                or b.addresses != FIXTURE_ADDRESSES
                or i.target_id != b.target_id or i.project_id != b.policy.project_id
                or i.environment_id != b.policy.environment_id or i.policy_sha256 != b.policy.digest
                or set(paths) != set(b.policy.scope.paths)
                or i.max_requests != count or i.max_requests > b.policy.max_requests):
            raise EgressDenied("JSON probe outside exact controlled fixture plan")

    @property
    def digest(self):
        i = self.intent
        payload = {"version": "controlled-json-probe-v1", "session": str(i.id),
                   "project": str(i.project_id), "environment": str(i.environment_id),
                   "target": str(i.target_id), "policy": i.policy_sha256,
                   "egress": self.binding.digest, "requests": i.max_requests,
                   "seconds": i.seconds, "contract": sha256(self.contract).hexdigest()}
        return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()

    @property
    def connector_plan(self):
        return ConnectorPlan(self.intent.id, self.binding.digest, self.binding.policy.scope,
                             self.binding.addresses, self.intent.max_requests, self.digest)


def observe_json(plan, path, *, expected_plan_sha256, socket_path, deadline, reserve, still_valid, manifest_sha256=None):
    """One exact GET, after committed admission, with no raw-body release.

    reserve/still_valid must be trusted callbacks. This prototype does not open
    or claim a database session and cannot establish OS isolation.
    """
    if type(plan) is not JsonProbePlan or plan.digest != expected_plan_sha256:
        raise EgressDenied("JSON probe plan mismatch")
    _remaining(deadline)
    digest, compiled = compile_contract(plan.contract)
    operations = dict(compiled)
    if type(path) is not str or path not in operations:
        raise EgressDenied("JSON probe path outside contract")
    b = plan.binding
    connector = plan.connector_plan
    if manifest_sha256 is not None:
        connector = replace(connector, json_binding_sha256=manifest_sha256)
    url = b.policy.scope.origin + path

    def send_reserved(ordinal, request):
        if (type(request) is not PinnedRequest or not b.permits_dial(
                request.hostname, request.address, request.path, request.port, request.method)):
            raise EgressDenied("Pinned JSON request outside binding")
        doc = request_pinned(socket_path, connector, ordinal, request.address,
                             request.path, deadline=deadline)
        if type(doc) is not JsonDocument:
            raise EgressDenied("Unexpected JSON response profile")
        return ReadResponse(doc.status, doc.body)

    response = read_durable(plan.intent, url, reserve=reserve, still_valid=still_valid,
                            resolve=b.resolve, reserved_transport=send_reserved)
    _remaining(deadline)
    return {"schema": "controlled-json-observation-v1", "source_kind": "controlled_tls_fixture",
            "probe_sha256": plan.digest, "contract_sha256": digest, "path": path, "method": "GET",
            "observed_status": response.status,
            "outcome": assess(response.status, "application/json", response.body, operations[path])}
