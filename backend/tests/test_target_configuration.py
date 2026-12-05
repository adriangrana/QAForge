from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from qaforge.target_configuration import proposal, present

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
PID, EID = UUID(int=1), UUID(int=2)
ORIGIN = "https://example.com"


def row():
    policy, hours = proposal(PID, EID, ORIGIN, ["/catalog", "/"], 10, 24)
    return {"id": UUID(int=3), "project_id": PID, "environment_id": EID,
            "origin": ORIGIN, "paths": ["/catalog", "/"], "max_requests": 10,
            "validity_hours": hours, "policy_sha256": policy.digest,
            "approved_at": None, "expires_at": None, "revoked_at": None}


@pytest.mark.parametrize("start,end,revoked,expected", [
    (None, None, None, "draft"), (0, 1, None, "approved"),
    (-1, 0, None, "expired"), (1, 2, None, "not_yet_valid"),
    (-1, 1, 0, "revoked"), (None, None, 0, "revoked"),
])
def test_states_never_enable_execution(start, end, revoked, expected):
    def moment(offset):
        return None if offset is None else NOW + timedelta(hours=offset)
    record = row()
    record.update(approved_at=moment(start), expires_at=moment(end), revoked_at=moment(revoked))
    view = present(record, NOW)
    assert view["status"] == expected and view["execution_enabled"] is False
    assert view["paths"] == ["/", "/catalog"]
    assert record["paths"] == ["/catalog", "/"]


@pytest.mark.parametrize("patch", [
    {"origin": "https://other.example.com"}, {"paths": ["/"]},
    {"max_requests": 11}, {"project_id": UUID(int=4)}, {"environment_id": UUID(int=5)},
    {"policy_sha256": "0" * 64},
])
def test_changed_policy_digest_is_rejected(patch):
    record = row()
    record.update(patch)
    with pytest.raises(ValueError, match="integrity mismatch"):
        present(record, NOW)


@pytest.mark.parametrize("hours", [0, 169, True, 1.5, "24"])
def test_invalid_validity(hours):
    with pytest.raises(ValueError):
        proposal(PID, EID, ORIGIN, ["/"], 10, hours)


@pytest.mark.parametrize("paths", [[], ["/", "/"], ["/a?secret=x"], ["/a/../b"], ("/",), [None]])
def test_invalid_routes(paths):
    with pytest.raises(ValueError):
        proposal(PID, EID, ORIGIN, paths, 10, 24)
