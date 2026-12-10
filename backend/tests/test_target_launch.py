from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from uuid import UUID

import pytest
from qaforge.target_configuration import proposal
from qaforge.target_launch import decode_plan, prepare_plan, verify_ready
from qaforge.target_session import SessionIntent

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
PID, EID, TID, SID = (UUID(int=i) for i in range(1, 5))
POLICY, _ = proposal(PID, EID, "https://example.com", ["/", "/catalog"], 5, 1)
INTENT = SessionIntent(SID, PID, EID, TID, POLICY.digest, 3, 10)
TARGET = {"id": TID, "project_id": PID, "environment_id": EID, "origin": POLICY.scope.origin,
          "paths": list(POLICY.scope.paths), "max_requests": 5, "validity_hours": 1,
          "policy_sha256": POLICY.digest, "approved_at": NOW, "expires_at": NOW+timedelta(hours=1), "revoked_at": None}
ENV = {"id": EID, "project_id": PID, "max_requests": 5, "seconds": 30, "max_states": 4}


def prepare(**patch):
    args = dict(intent=INTENT,target=TARGET,environment=ENV,session=None,addresses=("1.1.1.1","8.8.8.8"),
                start_path="/",max_pages=3,confirmed=True,now=NOW)
    return prepare_plan(**{**args, **patch})


def test_canonical_roundtrip():
    plan = prepare()
    assert decode_plan(plan.encode(),plan.digest) == plan
    assert prepare(addresses=("8.8.8.8","1.1.1.1","1.1.1.1")).digest == plan.digest
    assert plan.valid_until == NOW+timedelta(minutes=5)
    verify_ready(plan,TARGET,ENV,None,now=NOW+timedelta(seconds=1))


@pytest.mark.parametrize("patch", [{"confirmed":False},{"confirmed":1},{"session":{}},
    {"addresses":("127.0.0.1",)},{"addresses":("1.1.1.1","10.0.0.1")},
    {"start_path":"/outside"},{"max_pages":True},{"max_pages":4},
    {"environment":{**ENV,"max_states":2}},{"target":{**TARGET,"revoked_at":NOW}},
    {"target":{**TARGET,"approved_at":None}},{"now":NOW-timedelta(seconds=1)}])
def test_preparation_denials(patch):
    with pytest.raises(ValueError):
        prepare(**patch)


def test_expiry_never_extends_approval():
    plan=prepare(now=TARGET["expires_at"]-timedelta(seconds=2))
    assert plan.valid_until==TARGET["expires_at"]
    with pytest.raises(ValueError):
        verify_ready(plan,TARGET,ENV,None,now=plan.valid_until)


@pytest.mark.parametrize("kind",["extra","digest","ip","duplicate","whitespace","version","uuid"])
def test_integrity_and_canonical_encoding(kind):
    plan=prepare()
    raw=plan.encode()
    data=json.loads(raw)
    if kind=="digest":
        with pytest.raises(ValueError):
            decode_plan(raw,"0"*64)
        return
    if kind=="extra": data["unknown"]=1
    elif kind=="ip": data["addresses"]=["127.0.0.1"]
    elif kind=="version": data["version"]="unknown"
    elif kind=="uuid": data["session_id"]=data["session_id"].replace("-","")
    if kind=="duplicate": raw=b'{"version":"static-launch-v1",'+raw[1:]
    elif kind=="whitespace": raw+=b" "
    else: raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode("ascii")
    with pytest.raises(ValueError):
        decode_plan(raw,sha256(raw).hexdigest())


@pytest.mark.parametrize("target,environment,session,now",[
    ({**TARGET,"revoked_at":NOW},ENV,None,NOW), (TARGET,{**ENV,"seconds":1},None,NOW),
    (TARGET,ENV,{},NOW), (TARGET,ENV,None,NOW+timedelta(minutes=5)),
    (TARGET,ENV,None,NOW-timedelta(seconds=1))])
def test_recheck_denials(target,environment,session,now):
    with pytest.raises(ValueError):
        verify_ready(prepare(),target,environment,session,now=now)


def test_destination_change_changes_digest():
    assert prepare(addresses=("1.1.1.1",)).digest != prepare().digest
    with pytest.raises(ValueError):
        replace(prepare(),intent=replace(INTENT,target_id=UUID(int=99)))


def test_provisioning_review_binds_exact_public_firewall_and_role_isolation():
    from qaforge.target_firewall import render_public_firewall
    from qaforge.target_provisioning import provisioning_review
    plan = prepare()
    review = json.loads(provisioning_review(plan.encode(), plan.digest))
    assert review["manifest_sha256"] == plan.digest
    assert review["session_id"] == str(INTENT.id)
    assert review["egress_sha256"] == plan.binding.digest
    assert review["addresses"] == list(plan.binding.addresses)
    assert review["firewall_sha256"] == sha256(render_public_firewall(plan.binding.addresses).encode("ascii")).hexdigest()
    assert not review["external_execution"] and not review["kernel_verified"] and not review["images_verified"]
    assert review["authorization_is_runtime"]
    roles = {r["role"]: r for r in review["roles"]}
    assert {r["role"] for r in roles.values() if r["database_access"]} == {"broker"}
    assert roles["browser"]["network"] == "none"
    assert roles["browser"]["mounts"] == ["ipc:ro", "plan:ro"]
    assert roles["connector"]["network"] == roles["firewall-installer"]["network"] == "holder-namespace"
    assert roles["connector"]["capabilities"] == []
    assert roles["firewall-installer"]["capabilities"] == ["NET_ADMIN"]
    assert roles["firewall-installer"]["mounts"] == []
    with pytest.raises(ValueError):
        provisioning_review(plan.encode(), "0"*64)
    changed = prepare(addresses=("1.1.1.1",))
    other = json.loads(provisioning_review(changed.encode(), changed.digest))
    assert other["firewall_sha256"] != review["firewall_sha256"]

def test_static_broker_receipt_exact_and_minimized():
    from dataclasses import asdict
    from qaforge.target_broker_receipt import terminal_receipt, static_bound

    plan = prepare()
    row = {**asdict(plan.intent), "launch_manifest_sha256": plan.digest,
           "requests_used": 2, "close_reason": "completed", "created_at": NOW,
           "deadline_at": NOW+timedelta(seconds=10), "closed_at": NOW+timedelta(seconds=3),
           "private_unused_field": "not exported"}
    assert static_bound(plan, row)
    assert terminal_receipt(plan, row) == {
        "schema": "qaforge-static-broker-receipt-v1", "session_id": str(plan.intent.id),
        "manifest_sha256": plan.digest, "requests_used": 2, "close_reason": "completed"}
    assert not static_bound(replace(plan, start_path="/catalog"), row)


@pytest.mark.parametrize("patch", [
    {"launch_manifest_sha256": None}, {"launch_manifest_sha256": "0"*64},
    {"id": UUID(int=99)}, {"requests_used": True}, {"requests_used": 4},
    {"requests_used": -1}, {"close_reason": None}, {"close_reason": "unknown"},
    {"closed_at": None}, {"closed_at": NOW-timedelta(seconds=1)},
    {"deadline_at": NOW}, {"deadline_at": NOW+timedelta(seconds=11)}])
def test_static_broker_receipt_denials(patch):
    from dataclasses import asdict
    from qaforge.target_broker_receipt import terminal_receipt

    plan = prepare()
    row = {**asdict(plan.intent), "launch_manifest_sha256": plan.digest,
           "requests_used": 2, "close_reason": "completed", "created_at": NOW,
           "deadline_at": NOW+timedelta(seconds=10), "closed_at": NOW+timedelta(seconds=3)}
    with pytest.raises(ValueError):
        terminal_receipt(plan, {**row, **patch})
    with pytest.raises(ValueError):
        terminal_receipt(plan, None)
