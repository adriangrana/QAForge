"""Validation of real fixed fixture outcomes at the durable job boundary."""
from copy import deepcopy
import pytest

from qaforge.api_json_job import preset_bytes, preset_digest, validate_result, result_digest
from qaforge.api_json_runner import run


@pytest.mark.parametrize("mode,matched", [("clean", True), ("defective", False)])
def test_real_completion(mode, matched):
    result = run(preset_bytes(), mode)
    assert validate_result(result, mode, preset_digest()) == result
    assert result["all_matched"] is matched
    assert len(result_digest(result)) == 64


@pytest.fixture
def report():
    return run(preset_bytes(), "clean")


@pytest.mark.parametrize("field,value", [
    ("schema", "unknown"), ("source_kind", "external"), ("contract_sha256", "a"*64),
    ("mode", "defective"), ("complete", 1), ("all_matched", False),
    ("counts", {"matched": True}), ("audit", {"accepted": 3, "denied": False, "budget_denied": 0}),
    ("audit", {"accepted": 4, "denied": 0, "budget_denied": 0}), ("extra", "secret")])
def test_bad_envelope(report, field, value):
    report[field] = value
    with pytest.raises(ValueError):
        validate_result(report, "clean", preset_digest())


@pytest.mark.parametrize("field,value", [("path", "/outside"), ("method", "POST"),
    ("observed_status", True), ("observed_status", 503), ("outcome", "unavailable"),
    ("outcome", "undeclared_status"), ("raw", "secret")])
def test_bad_observation(report, field, value):
    report["items"][0][field] = value
    with pytest.raises(ValueError):
        validate_result(report, "clean", preset_digest())


def test_wrong_member_order_and_digest(report):
    changed = deepcopy(report)
    changed["items"].reverse()
    with pytest.raises(ValueError):
        validate_result(changed, "clean", preset_digest())
    with pytest.raises(ValueError):
        validate_result(report, "clean", "b"*64)
