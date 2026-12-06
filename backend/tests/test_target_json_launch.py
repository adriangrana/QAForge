from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import time

import pytest

from test_target_json_gateway import PLAN, plan_with_minimum
from qaforge import target_json_launch as launch
from qaforge.target_launch import decode_plan
from qaforge.target_gateway import AdmissionDenied

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
I=PLAN.intent
B=PLAN.binding
TARGET={"id":I.target_id,"project_id":I.project_id,"environment_id":I.environment_id,
        "origin":B.policy.scope.origin,"paths":list(B.policy.scope.paths),
        "max_requests":B.policy.max_requests,"validity_hours":1,"policy_sha256":I.policy_sha256,
        "approved_at":NOW,"expires_at":NOW+timedelta(hours=1),"revoked_at":None}
ENV={"id":I.environment_id,"project_id":I.project_id,"max_requests":3,"max_states":3,"seconds":30}


def prepare(**patch):
    return launch.prepare_json_plan(**{**dict(intent=I,target=TARGET,environment=ENV,session=None,
        addresses=B.addresses,contract=PLAN.contract,confirmed=True,now=NOW),**patch})


def test_roundtrip_and_domain_separation():
    plan=prepare()
    assert launch.decode_json_plan(plan.encode(),plan.digest)==plan
    assert plan.connector_plan.digest!=PLAN.connector_plan.digest
    assert plan.digest!=prepare(contract=plan_with_minimum(8).contract).digest
    with pytest.raises(ValueError):
        decode_plan(plan.encode(),plan.digest)
    assert plan.valid_until==NOW+timedelta(minutes=5)


@pytest.mark.parametrize("patch",[
    {"confirmed":False},{"confirmed":1},{"session":{}},{"addresses":("127.0.0.1",)},
    {"addresses":("8.8.8.8",)},{"contract":PLAN.contract+b" "},
    {"environment":{**ENV,"max_states":0}},{"environment":{**ENV,"seconds":1}},
    {"target":{**TARGET,"revoked_at":NOW}},{"target":{**TARGET,"approved_at":None}},
    {"now":NOW-timedelta(seconds=1)}])
def test_preparation_denied(patch):
    with pytest.raises(ValueError):
        prepare(**patch)


@pytest.mark.parametrize("kind",["extra","hash","contract","duplicate","whitespace","version","time"])
def test_noncanonical_manifest(kind):
    plan=prepare()
    raw=plan.encode()
    if kind=="hash":
        with pytest.raises(ValueError):
            launch.decode_json_plan(raw,"0"*64)
        return
    data=json.loads(raw)
    if kind=="extra":
        data["unexpected"]=1
    elif kind=="contract":
        data["contract"]=plan_with_minimum(8).contract.decode("ascii")
    elif kind=="version":
        data["version"]="static-launch-v1"
    elif kind=="time":
        data["valid_until"]=(NOW+timedelta(minutes=6)).isoformat()
    raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode("ascii")
    if kind=="whitespace":
        raw+=b" "
    elif kind=="duplicate":
        raw=b'{"version":"controlled-json-launch-v1",'+raw[1:]
    with pytest.raises(ValueError):
        launch.decode_json_plan(raw,sha256(raw).hexdigest())


def test_expiry_and_live_recheck():
    plan=prepare(now=TARGET["expires_at"]-timedelta(seconds=2))
    assert plan.valid_until==TARGET["expires_at"]
    for target,now in [(TARGET,plan.valid_until),({**TARGET,"revoked_at":NOW},plan.prepared_at)]:
        with pytest.raises(ValueError):
            launch.verify_json_ready(plan,target,ENV,None,now=now)


def test_batch_exact_identity_and_no_partial(monkeypatch):
    plan=prepare()
    calls=[]
    def fake(probe,path,**kwargs):
        assert probe==PLAN and kwargs["manifest_sha256"]==plan.digest
        assert kwargs["expected_plan_sha256"]==PLAN.digest
        calls.append(path)
        return {"outcome":"value_mismatch"}
    monkeypatch.setattr(launch,"observe_json",fake)
    args=dict(socket_path="/absent",deadline=time.monotonic()+3,reserve=None,still_valid=None)
    with pytest.raises(ValueError):
        launch.observe_contract(plan,expected_sha256="0"*64,**args)
    assert calls==[]
    report=launch.observe_contract(plan,expected_sha256=plan.digest,**args)
    assert calls==list(plan.paths)
    assert report["complete"] is True and report["all_matched"] is False
    assert report["launch_manifest_sha256"]==plan.digest
    def failure(*a,**k):
        raise AdmissionDenied("fixture")
    monkeypatch.setattr(launch,"observe_json",failure)
    with pytest.raises(AdmissionDenied):
        launch.observe_contract(plan,expected_sha256=plan.digest,**args)
