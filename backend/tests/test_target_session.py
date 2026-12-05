from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from qaforge.target_session import SessionDenied, SessionIntent, can_admit, start_deadline
from qaforge.target_configuration import proposal

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
PID, EID, TID, SID = (UUID(int=i) for i in range(1, 5))
ORIGIN = "https://example.com"
POLICY, _ = proposal(PID, EID, ORIGIN, ["/", "/catalog"], 10, 1)
INTENT = SessionIntent(SID, PID, EID, TID, POLICY.digest, 3, 10)
TARGET = {"id": TID, "project_id": PID, "environment_id": EID, "origin": ORIGIN,
          "paths": ["/", "/catalog"], "max_requests": 10, "validity_hours": 1,
          "policy_sha256": POLICY.digest, "approved_at": NOW,
          "expires_at": NOW + timedelta(hours=1), "revoked_at": None}
ENV = {"id": EID, "project_id": PID, "max_requests": 10, "seconds": 30}
SESSION = {**asdict(INTENT), "created_at": NOW, "deadline_at": NOW + timedelta(seconds=10),
           "closed_at": None, "close_reason": None, "requests_used": 0}


def test_exact_binding():
    assert start_deadline(INTENT, TARGET, ENV, NOW) == SESSION["deadline_at"]
    assert can_admit(INTENT, TARGET, ENV, SESSION, ORIGIN + "/catalog", "GET", now=NOW)
    assert can_admit(INTENT, TARGET, ENV, {**SESSION, "requests_used": 2}, ORIGIN + "/", "GET", now=NOW)


def test_deadline_never_extends_approval():
    late = TARGET["expires_at"] - timedelta(seconds=2)
    assert start_deadline(INTENT, TARGET, ENV, late) == TARGET["expires_at"]


@pytest.mark.parametrize("patch", [{"id": UUID(int=0)}, {"policy_sha256": "x"*64},
    {"max_requests": True}, {"max_requests": 101}, {"seconds": 46}, {"seconds": 0}])
def test_invalid_intent(patch):
    with pytest.raises(SessionDenied):
        replace(INTENT, **patch)


@pytest.mark.parametrize("patch", [{"revoked_at": NOW}, {"approved_at": None},
    {"expires_at": NOW + timedelta(hours=2)}, {"project_id": UUID(int=8)},
    {"environment_id": UUID(int=9)}, {"id": UUID(int=10)}, {"paths": ["/"]},
    {"policy_sha256": "0"*64}])
def test_invalid_approval(patch):
    target = {**TARGET, **patch}
    with pytest.raises(ValueError):
        start_deadline(INTENT, target, ENV, NOW)
    assert not can_admit(INTENT, target, ENV, SESSION, ORIGIN + "/", "GET", now=NOW)


@pytest.mark.parametrize("patch", [{"max_requests": 2}, {"seconds": 9}, {"project_id": UUID(int=7)}, {"id": UUID(int=8)}])
def test_environment_cannot_widen(patch):
    env = {**ENV, **patch}
    with pytest.raises(SessionDenied):
        start_deadline(INTENT, TARGET, env, NOW)
    assert not can_admit(INTENT, TARGET, env, SESSION, ORIGIN + "/", "GET", now=NOW)


@pytest.mark.parametrize("patch", [{"requests_used": 3}, {"requests_used": -1}, {"requests_used": True},
    {"closed_at": NOW}, {"close_reason": "cancelled"}, {"deadline_at": NOW + timedelta(seconds=11)},
    {"created_at": NOW + timedelta(seconds=1)}, {"max_requests": 4}, {"target_id": UUID(int=9)},
    {"id": UUID(int=9)}, {"project_id": UUID(int=9)}, {"environment_id": UUID(int=9)}])
def test_session_denials(patch):
    assert not can_admit(INTENT, TARGET, ENV, {**SESSION, **patch}, ORIGIN + "/", "GET", now=NOW)


@pytest.mark.parametrize("url,method,now", [(ORIGIN+"/other", "GET", NOW), (ORIGIN+"/", "POST", NOW),
    (ORIGIN+"/?x=1", "GET", NOW), (ORIGIN+"/", "GET", NOW-timedelta(seconds=1)),
    (ORIGIN+"/", "GET", SESSION["deadline_at"]), (ORIGIN+"/", "GET", NOW.replace(tzinfo=None))])
def test_request_denials(url, method, now):
    assert not can_admit(INTENT, TARGET, ENV, SESSION, url, method, now=now)
