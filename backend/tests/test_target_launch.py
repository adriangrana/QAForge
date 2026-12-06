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
