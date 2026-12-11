from dataclasses import replace
from hashlib import sha256
from uuid import UUID

import pytest

from qaforge.auth_plan import AuthPlan, prepare_auth_plan, decode_auth_plan

P, E, OTHER = (UUID(int=i) for i in (1, 2, 3))
ROW = {"project_id": P, "id": E, "scope_version": "http-demo-form-v1",
       "max_actions": 60, "max_states": 10, "max_requests": 100, "seconds": 45}


def test_exact_scoped_profiles():
    reader = prepare_auth_plan(P, E, ROW, "fixture:reader", confirmed=True)
    editor = prepare_auth_plan(P, E, ROW, "fixture:editor", confirmed=True)
    assert (reader.profile, reader.requests, reader.actions) == ("reader", 8, 12)
    assert (editor.profile, editor.requests, editor.actions) == ("editor", 10, 14)
    assert editor.seconds == 30
    assert decode_auth_plan(editor.encode(), editor.digest, P, E) == editor
    assert reader.digest != editor.digest
    assert replace(editor, environment_id=OTHER).digest != editor.digest
    assert prepare_auth_plan(P, E, {**ROW, "scope_version": "http-demo-v1"},
                             "fixture:reader", confirmed=True).profile == "reader"


@pytest.mark.parametrize("patch,identity,confirmed", [
    ({}, "fixture:legacy", True), ({}, "env:REAL_PASSWORD", True),
    ({}, "fixture:reader", False), ({}, "fixture:reader", 1),
    ({"project_id": OTHER}, "fixture:reader", True),
    ({"id": OTHER}, "fixture:reader", True),
    ({"scope_version": "http-demo-v1"}, "fixture:editor", True),
    ({"scope_version": "unknown"}, "fixture:reader", True),
    ({"max_requests": 7}, "fixture:reader", True),
    ({"max_actions": 13}, "fixture:editor", True),
    ({"seconds": True}, "fixture:reader", True)])
def test_prepare_denials(patch, identity, confirmed):
    with pytest.raises(ValueError):
        prepare_auth_plan(P, E, {**ROW, **patch}, identity, confirmed=confirmed)


def test_integrity_and_scope_denials():
    plan = prepare_auth_plan(P, E, ROW, "fixture:reader", confirmed=True)
    raw = plan.encode()
    with pytest.raises(ValueError):
        decode_auth_plan(raw, "0"*64, P, E)
    with pytest.raises(ValueError):
        decode_auth_plan(raw, plan.digest, P, OTHER)
    with pytest.raises(ValueError):
        decode_auth_plan(raw, plan.digest, OTHER, E)
    for changed in (raw+b" ", raw.replace(b'"schema":', b'"extra":1,"schema":'),
                    raw.replace(b'"seconds":30', b'"seconds":true')):
        with pytest.raises(ValueError):
            decode_auth_plan(changed, sha256(changed).hexdigest(), P, E)
    with pytest.raises(ValueError):
        AuthPlan(P, E, "http-demo-v1", "fixture:editor", 30)
