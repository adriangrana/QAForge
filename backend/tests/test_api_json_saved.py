"""Canonical saved contract and custom result binding tests."""
import json
import os
import subprocess
import sys
from pathlib import Path
import pytest

from qaforge.api_json_saved import canonical_contract, verify_saved, name_value
from qaforge.api_json_job import preset_bytes, preset_digest, validate_result
from qaforge.api_json_runner import run


def health():
    spec = json.loads(preset_bytes())
    spec["paths"] = {"/api/health": spec["paths"]["/api/health"]}
    return spec


def encoded(spec):
    return json.dumps(spec).encode()


def test_canonical_identity_and_minimization():
    spec = health()
    first, digest, count = canonical_contract(encoded(spec))
    spec["info"] = {"title":"private-canary","version":"1"}
    spec["paths"]["/api/health"]["get"]["responses"]["200"]["description"] = "private-canary"
    assert canonical_contract(encoded(spec)) == (first,digest,count)
    assert b"private-canary" not in first
    assert count == 1 and digest != preset_digest()
    assert verify_saved(first,digest,count) == first
    assert canonical_contract(preset_bytes())[1] == preset_digest()


@pytest.mark.parametrize("kind", ["digest","count","noncanonical","unsupported"])
def test_verify_rejects(kind):
    raw,digest,count = canonical_contract(encoded(health()))
    if kind == "digest":
        digest = "a"*64
    elif kind == "count":
        count = 2
    elif kind == "noncanonical":
        raw += b" "
    else:
        raw = raw.replace(b"http://qaforge-api.invalid",b"https://example.com")
    with pytest.raises(ValueError):
        verify_saved(raw,digest,count)


@pytest.mark.parametrize("name", ["", " leading", "trailing ", "a"*81, "line\nbreak", "é"])
def test_name_rejected(name):
    with pytest.raises(ValueError):
        name_value(name)


def test_user_assertions_and_exact_member_count():
    spec = health()
    schema = spec["paths"]["/api/health"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    schema["properties"]["ready"]["const"] = False
    raw,digest,_ = canonical_contract(encoded(spec))
    for mode,expected in [("clean","value_mismatch"),("defective","matched")]:
        result = run(raw,mode)
        assert validate_result(result,mode,digest,raw) == result
        assert result["items"] == [{"path":"/api/health","method":"GET","observed_status":200,"outcome":expected}]
        assert result["audit"]["accepted"] == 1
        with pytest.raises(ValueError):
            validate_result(result,mode,preset_digest())
        with pytest.raises(ValueError):
            validate_result(run(preset_bytes(),mode),mode,digest,raw)


def test_supervised_saved_contract(tmp_path):
    raw,digest,_ = canonical_contract(encoded(health()))
    path = tmp_path/"contract.json"
    output = tmp_path/"report.json"
    path.write_bytes(raw)
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    cmd = [sys.executable,"-m","qaforge.api_json_job","--mode","defective","--contract-sha256",digest,
           "--contract-file",str(path),"--output",str(output)]
    assert subprocess.run(cmd,env=env,timeout=10).returncode == 0
    report = json.loads(output.read_text())
    assert validate_result(report,"defective",digest,raw)["counts"] == {"value_mismatch":1}
    output.unlink()
    path.write_bytes(raw+b" ")
    assert subprocess.run(cmd,env=env,timeout=10).returncode == 2
    assert not output.exists()
