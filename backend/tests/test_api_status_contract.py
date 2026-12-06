from copy import deepcopy
from hashlib import sha256
import json
import pytest

from qaforge.api_status_contract import check_status_contract, EvidenceConflict
from qaforge.target_report import normalize_report, report_digest


def evidence():
    paths = ("/", "/catalog", "/missing", "/unavailable")
    payload = {"states": [
        {"path": "/", "http_status": 200, "outcome": "observed", "links_truncated": False},
        {"path": "/catalog", "http_status": 404, "outcome": "observed", "links_truncated": False},
        {"path": "/unavailable", "http_status": None, "outcome": "unavailable", "links_truncated": False}],
        "observed_links": [["/", "/catalog"], ["/", "/unavailable"]],
        "stop_reason": "frontier_exhausted"}
    report = normalize_report(payload, paths=paths, start_path="/", max_pages=4, requests_used=3)
    report.update(start_path="/", max_pages=4, source_kind="controlled_fixture")
    return {"report": report, "report_sha256": report_digest(report), "source_kind": "controlled_fixture",
            "close_reason": "completed", "paths": paths, "origin": "https://example.com",
            "requests_used": 3, "max_requests": 4, "project_id": "p", "environment_id": "e",
            "session_id": "s", "target_id": "t", "policy_sha256": "a"*64, "launch_manifest_sha256": "b"*64}


def contract(paths=None, **extra):
    if paths is None:
        paths = {p: {"get": {"responses": {"200": {}}}} for p in evidence()["paths"]}
    return json.dumps({"openapi": "3.1.0", "paths": paths, **extra}).encode()


def test_actual_status_only_and_missing_evidence():
    row = evidence()
    before = deepcopy(row)
    raw = contract()
    result = check_status_contract(row, raw)
    assert result["counts"] == {"declared": 1, "undeclared": 1, "unverified": 2}
    assert [i["evidence_state"] for i in result["items"]] == ["observed", "observed", "not_visited", "unavailable"]
    assert result["items"][1]["observed_status"] == 404
    assert not result["all_eligible_observed"]
    assert not result["execution_enabled"] and not result["persisted"]
    assert result["contract_sha256"] == sha256(raw).hexdigest()
    assert result["report_sha256"] == row["report_sha256"]
    assert result["classification"] == "status_assertions_only"
    assert row == before


def test_declared_error_not_health_assertion():
    result = check_status_contract(evidence(), contract({"/catalog": {"get": {"responses": {"404": {}}}}}))
    assert result["counts"] == {"declared": 1, "undeclared": 0, "unverified": 0}
    assert result["all_eligible_observed"]
    assert result["items"][0]["observed_status"] == 404


def test_skipped_do_not_leak():
    paths = {"/private-canary": {"get": {"responses": {"200": {}}}},
             "/": {"post": {}, "get": {"security": [{"secret": []}], "responses": {"200": {}}}},
             "/catalog": {"get": {"responses": {"200": {}}}}}
    result = check_status_contract(evidence(), contract(paths))
    assert len(result["items"]) == 1
    assert result["skipped"]["outside_scope"] == result["skipped"]["non_get"] == result["skipped"]["authentication_or_parameters"] == 1
    assert "private-canary" not in json.dumps(result) and "secret" not in json.dumps(result)


def test_empty_is_not_coverage():
    result = check_status_contract(evidence(), contract({"/outside": {"get": {"responses": {"200": {}}}}}))
    assert not result["items"] and not result["all_eligible_observed"]


@pytest.mark.parametrize("key,value", [("launch_manifest_sha256", None), ("launch_manifest_sha256","x"*64),
    ("report_sha256","0"*64), ("close_reason","failed"), ("source_kind","untrusted"), ("requests_used",1),
    ("max_requests",1), ("paths",("/catalog",)), ("origin","http://example.com")])
def test_bad_evidence(key,value):
    row=evidence()
    row[key]=value
    with pytest.raises(EvidenceConflict):
        check_status_contract(row,contract())


def test_rehashed_invalid_report():
    row=evidence()
    row["report"]["states"][1]["http_status"]=201
    row["report_sha256"]=report_digest(row["report"])
    with pytest.raises(EvidenceConflict):
        check_status_contract(row,contract())


@pytest.mark.parametrize("raw", [b"", b"x"*262145, b'{"openapi":"3.1.0","paths":{},"paths":{}}',
    b'{"openapi":"3.1.0","paths":{},"servers":[{"url":"https://other.example.com"}]}', b"not-json"])
def test_bad_contract(raw):
    with pytest.raises(ValueError) as error:
        check_status_contract(evidence(),raw)
    assert not isinstance(error.value,EvidenceConflict)
