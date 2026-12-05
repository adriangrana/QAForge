from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from qaforge.target_authorization import ReadApproval, ReadPolicy, permits
from qaforge.target_scope import ProposedReadScope

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
URL = "https://example.com/catalog"
POLICY = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope("https://example.com", ("/", "/catalog")), 5)
APPROVAL = ReadApproval(UUID(int=3), POLICY, NOW, NOW + timedelta(hours=1))


def check(approval=APPROVAL, policy=POLICY, url=URL, method="GET", **kwargs):
    return permits(approval, policy, url, method, **{"now": NOW, "revoked": False, "requests_used": 0, **kwargs})


def test_exact_approval_and_equivalent_path_order():
    assert check()
    equivalent = replace(POLICY, scope=ProposedReadScope(POLICY.scope.origin, tuple(reversed(POLICY.scope.paths))))
    assert POLICY.digest == equivalent.digest
    assert check(policy=equivalent)
    assert check(requests_used=4)


@pytest.mark.parametrize("policy", [
    replace(POLICY, project_id=UUID(int=4)), replace(POLICY, environment_id=UUID(int=5)),
    replace(POLICY, max_requests=4), replace(POLICY, max_requests=6),
    replace(POLICY, scope=ProposedReadScope("https://other.example.com", ("/", "/catalog"))),
    replace(POLICY, scope=ProposedReadScope(POLICY.scope.origin, ("/catalog",))),
    replace(POLICY, scope=ProposedReadScope(POLICY.scope.origin, ("/", "/catalog", "/extra"))),
])
def test_changed_policy_requires_new_approval(policy):
    assert policy.digest != POLICY.digest
    assert not check(policy=policy)


@pytest.mark.parametrize("kwargs", [
    {"approval": None}, {"revoked": True}, {"revoked": None}, {"revoked": 0},
    {"now": NOW - timedelta(seconds=1)}, {"now": APPROVAL.expires_at},
    {"now": NOW.replace(tzinfo=None)}, {"now": "not a timestamp"},
    {"requests_used": 5}, {"requests_used": -1}, {"requests_used": True},
    {"method": "POST"}, {"method": "HEAD"}, {"url": URL + "?secret=x"},
    {"url": POLICY.scope.origin + "/extra"},
])
def test_denials(kwargs):
    assert not check(**kwargs)


@pytest.mark.parametrize("kwargs", [
    {"max_requests": True}, {"max_requests": 0}, {"max_requests": 101},
    {"project_id": UUID(int=0)}, {"environment_id": "dev"}, {"scope": None},
])
def test_invalid_policy(kwargs):
    with pytest.raises(ValueError):
        replace(POLICY, **kwargs)


@pytest.mark.parametrize("kwargs", [
    {"expires_at": NOW}, {"expires_at": NOW - timedelta(seconds=1)},
    {"expires_at": NOW + timedelta(days=7, seconds=1)},
    {"approved_at": NOW.replace(tzinfo=None)}, {"approval_id": UUID(int=0)},
])
def test_invalid_approval(kwargs):
    with pytest.raises(ValueError):
        replace(APPROVAL, **kwargs)
