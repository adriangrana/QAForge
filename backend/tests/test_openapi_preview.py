import json

import pytest
from qaforge.openapi_preview import MAX_CONTRACT_BYTES, preview_contract
from qaforge.target_scope import ProposedReadScope

SCOPE = ProposedReadScope("https://example.com", ("/", "/catalog"))


def document(**patch):
    return {"openapi": "3.1.0", "servers": [{"url": SCOPE.origin}],
            "paths": {"/catalog": {"get": {"responses": {"200": {"description": "ok"}}}}}, **patch}


def preview(spec):
    return preview_contract(json.dumps(spec).encode(), SCOPE)


def test_exact_intersection_does_not_echo_ignored_content():
    spec = document(paths={"/catalog": {"get": {"responses": {"404": {}, "200": {}},
                                               "description": "private-canary"}, "post": {}},
                           "/outside-private": {"get": {"responses": {"200": {}}}}})
    result = preview(spec)
    assert result["eligible"] == [{"path": "/catalog", "method": "GET", "declared_statuses": [200, 404]}]
    assert result["skipped"]["outside_scope"] == result["skipped"]["non_get"] == 1
    assert not result["execution_enabled"] and not result["persisted"]
    assert "private-canary" not in json.dumps(result) and "outside-private" not in json.dumps(result)


@pytest.mark.parametrize("patch", [{"servers": [{"url": "https://other.example.com"}]},
    {"servers": [{"url": SCOPE.origin, "variables": {}}]}, {"openapi": "2.0"}, {"paths": []},
    {"paths": {f"/{i}": {} for i in range(501)}}])
def test_invalid_document_denied(patch):
    with pytest.raises(ValueError):
        preview(document(**patch))


@pytest.mark.parametrize("patch,reason", [({"parameters": [{}]}, "authentication_or_parameters"),
    ({"security": [{"token": []}]}, "authentication_or_parameters"),
    ({"requestBody": {}}, "authentication_or_parameters"), ({"callbacks": {}}, "authentication_or_parameters"),
    ({"servers": [{"url": "https://other.example.com"}]}, "unsupported_operation"),
    ({"responses": {"200": {"$ref": "https://other.example.com/private"}}}, "unsupported_operation"),
    ({"responses": {"default": {}}}, "unsupported_responses"),
    ({"responses": {"2XX": {}}}, "unsupported_responses")])
def test_unsupported_operation_never_becomes_eligible(patch, reason):
    result = preview(document(paths={"/catalog": {"get": {"responses": {"200": {}}, **patch}}}))
    assert result["eligible"] == [] and result["skipped"][reason] == 1


def test_inherited_security_requires_explicit_empty_override():
    secured = document(security=[{"token": []}])
    assert preview(secured)["eligible"] == []
    secured["paths"]["/catalog"]["get"]["security"] = []
    assert len(preview(secured)["eligible"]) == 1


@pytest.mark.parametrize("raw", [b"{}", b"\xff", b"x"*(MAX_CONTRACT_BYTES+1),
    b'{"openapi":"3.1.0","openapi":"3.0.0","paths":{}}',
    b'{"openapi":"3.1.0","paths":{},"value":NaN}'])
def test_malformed_oversized_or_duplicate_json_denied(raw):
    with pytest.raises(ValueError):
        preview_contract(raw, SCOPE)
