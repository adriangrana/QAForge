from copy import deepcopy
from hashlib import sha256
import pytest
from test_target_json_launch import prepare
from qaforge.target_json_report import validate_report,report_digest


@pytest.fixture
def evidence():
    plan=prepare()
    digest=sha256(plan.probe.contract).hexdigest()
    item={"schema":"controlled-json-observation-v1","source_kind":"controlled_tls_fixture",
          "probe_sha256":plan.probe.digest,"contract_sha256":digest,"path":plan.paths[0],
          "method":"GET","observed_status":200,"outcome":"matched"}
    report={"schema":"controlled-json-batch-v1","source_kind":"controlled_tls_fixture",
        "session_id":str(plan.intent.id),"launch_manifest_sha256":plan.digest,"contract_sha256":digest,
        "items":[item],"counts":{"matched":1},"complete":True,"all_matched":True}
    return plan,report


def test_exact_report(evidence):
    plan,report=evidence
    assert validate_report(plan,report,1)==report
    assert len(report_digest(report))==64


@pytest.mark.parametrize("field,value",[
    ("schema","unknown"),("source_kind","external"),("session_id","unknown"),
    ("launch_manifest_sha256","a"*64),("contract_sha256","a"*64),("items",[]),
    ("complete",1),("all_matched",False),("counts",{"matched":True}),("body","private")])
def test_bad_envelope(evidence,field,value):
    plan,report=evidence
    report[field]=value
    with pytest.raises(ValueError):
        validate_report(plan,report,1)


@pytest.mark.parametrize("field,value",[
    ("path","/outside"),("method","POST"),("schema","unknown"),("source_kind","external"),
    ("probe_sha256","a"*64),("contract_sha256","a"*64),("observed_status",True),
    ("observed_status",302),("observed_status",503),("outcome","undeclared_status"),
    ("outcome","invalid_media_type"),("headers",{"secret":"private"})])
def test_bad_item(evidence,field,value):
    plan,report=evidence
    report["items"][0][field]=value
    with pytest.raises(ValueError):
        validate_report(plan,report,1)


@pytest.mark.parametrize("used",[0,2,True])
def test_attempt_count(evidence,used):
    plan,report=evidence
    with pytest.raises(ValueError):
        validate_report(plan,report,used)


def test_declared_error_distinction(evidence):
    plan,report=evidence
    report["items"][0].update(observed_status=503,outcome="undeclared_status")
    report.update(counts={"undeclared_status":1},all_matched=False)
    assert validate_report(plan,report,1)==report
