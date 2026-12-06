"""Pure contract controls and genuine local HTTP execution."""
import copy
import http.client
import json
import pytest

from qaforge.api_json_contract import ORIGIN, MAX_BYTES, compile_contract, assess
from qaforge.api_json_fixture import fixture
from qaforge.api_json_runner import run


def spec():
    def op(name, rule):
        return {"get": {"responses": {"200": {"content": {"application/json": {
            "schema": {"type": "object", "properties": {name: rule}, "required": [name],
                       "additionalProperties": False}}}}}}}
    return {"openapi": "3.1.0", "servers": [{"url": ORIGIN}], "paths": {
        "/api/health": op("ready", {"type": "boolean", "const": True}),
        "/api/inventory": op("stock", {"type": "integer"}),
        "/api/version": op("version", {"type": "string", "const": "fixture-v1"})}}


def encode(s):
    return json.dumps(s).encode()


@pytest.mark.parametrize("mode,expected", [("clean", ["matched"]*3),
    ("defective", ["value_mismatch", "schema_mismatch", "undeclared_status"])])
def test_real_fixture(mode, expected):
    result = run(encode(spec()), mode)
    assert [i["outcome"] for i in result["items"]] == expected
    assert result["audit"] == {"accepted": 3, "denied": 0, "budget_denied": 0}
    assert result["complete"] and result["all_matched"] == (mode == "clean")
    assert [i["observed_status"] for i in result["items"]] == ([200,200,200] if mode == "clean" else [200,200,503])
    assert '"ready"' not in json.dumps(result) and '"stock"' not in json.dumps(result)


@pytest.mark.parametrize("raw", [b"", b"x"*(MAX_BYTES+1), b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1.5}'])
def test_invalid_json(raw):
    with pytest.raises(ValueError):
        compile_contract(raw)


@pytest.mark.parametrize("mutation", ["origin", "path", "method", "parameter", "ref", "keyword", "required", "constant", "status"])
def test_unsupported_contract(mutation):
    s = spec()
    entry = s["paths"]["/api/health"]
    schema = entry["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    if mutation == "origin":
        s["servers"][0]["url"] = "https://example.com"
    elif mutation == "path":
        s["paths"]["/api/health?x=1"] = entry
    elif mutation == "method":
        entry["post"] = entry["get"]
    elif mutation == "parameter":
        entry["get"]["parameters"] = []
    elif mutation == "ref":
        schema["$ref"] = "https://example.com/schema"
    elif mutation == "keyword":
        schema["properties"]["ready"]["minimum"] = 1
    elif mutation == "required":
        schema["required"] = ["missing"]
    elif mutation == "constant":
        schema["properties"]["ready"]["const"] = 1
    elif mutation == "status":
        entry["get"]["responses"]["default"] = entry["get"]["responses"]["200"]
    with pytest.raises(ValueError):
        compile_contract(encode(s))


@pytest.mark.parametrize("status,media,body,outcome", [
    (404,"application/json",b"{}","undeclared_status"),
    (200,"text/html",b"{}","invalid_media_type"),
    (200,"application/json",b'{"ready":true,"ready":true}',"invalid_json"),
    (200,"application/json",b'{"ready":1}',"schema_mismatch"),
    (200,"application/json",b'{}',"schema_mismatch"),
    (200,"application/json",b'{"ready":true,"x":1}',"schema_mismatch"),
    (200,"application/json",b'{"ready":false}',"value_mismatch"),
    (200,"application/json",b'{"ready":true}',"matched")])
def test_assess(status, media, body, outcome):
    _, operations = compile_contract(encode(spec()))
    assert assess(status, media, body, operations[0][1]) == outcome


def test_fixture_denies_unknown_and_spends_budget():
    with fixture("clean", 3) as (port, audit):
        for method,path,host,status in [
            ("GET","/api/health","example.com",403),
            ("POST","/api/health","qaforge-api.invalid",403),
            ("GET","/api/health?x=1","qaforge-api.invalid",403),
            ("GET","/api/health","qaforge-api.invalid",429)]:
            client=http.client.HTTPConnection("127.0.0.1",port,timeout=1)
            try:
                client.request(method,path,headers={"Host":host})
                response=client.getresponse()
                assert response.status==status
                response.read()
            finally:
                client.close()
    assert audit == {"accepted":0,"denied":3,"budget_denied":1}
