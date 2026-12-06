from uuid import UUID
import pytest
from qaforge.suite_model import summarize, validate_members

IDS = [UUID(int=1), UUID(int=2)]

def test_valid_ordered_members():
    assert validate_members("Smoke", IDS) is None

@pytest.mark.parametrize("name,ids", [("", IDS), (" Smoke", IDS), ("x"*81, IDS),
    ("bad\nname", IDS), ("Smoke", []), ("Smoke", IDS*2), ("Smoke", [UUID(int=0)]),
    ("Smoke", [UUID(int=i) for i in range(1,12)]), ("Smoke", ["1"])])
def test_invalid_members(name, ids):
    with pytest.raises(ValueError):
        validate_members(name, ids)

def job(status, outcome=None):
    return {"status":status,"replay_result":None if outcome is None else {"outcome":outcome}}

@pytest.mark.parametrize("items,status,outcome", [
    ([job("queued"),job("queued")],"queued",None),
    ([job("running"),job("queued")],"in_progress",None),
    ([job("cancelling"),job("completed","reproduced")],"in_progress",None),
    ([job("completed","not_observed"),job("queued")],"in_progress",None),
    ([job("completed","not_observed"),job("completed","not_observed")],"terminal","not_observed"),
    ([job("completed","not_observed"),job("completed","reproduced")],"terminal","reproduced"),
    ([job("failed"),job("completed","reproduced")],"terminal","incomplete"),
    ([job("cancelled"),job("completed","not_observed")],"terminal","incomplete"),
    ([job("completed","diverged")],"terminal","incomplete"),
    ([job("completed")],"terminal","incomplete"),
])
def test_aggregate(items,status,outcome):
    result=summarize(items)
    assert result["status"]==status and result["outcome"]==outcome
    assert result["total"]==len(items)==sum(result["counts"].values())

@pytest.mark.parametrize("items", [[], [job("unknown")], [job("queued")]*11])
def test_invalid_execution(items):
    with pytest.raises(ValueError):
        summarize(items)
