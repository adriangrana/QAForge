"""Pure output-boundary controls, collected by the regular regression suite."""
import pytest
from qaforge.ui_probe import validate_snapshot


def sample():
    return {"version": "ui-probe-v1", "viewport": {"width": 390, "height": 844},
            "scanned": 2, "truncated": False, "candidates": [
                {"code": "UI_TEXT_CLIPPED", "index": 1, "pixels": 15}]}


def test_minimized_snapshot():
    assert validate_snapshot(sample()) == sample()


@pytest.mark.parametrize("patch", [
    {"code": "unknown"}, {"index": 2}, {"index": True}, {"pixels": 2},
    {"pixels": 1000001}, {"pixels": None}, {"text": "secret-canary"},
    {"code": "UI_HORIZONTAL_OVERFLOW"}, {"code": "UI_BROKEN_IMAGE"},
])
def test_invalid_candidate_rejected(patch):
    snapshot = sample()
    snapshot["candidates"][0].update(patch)
    with pytest.raises(ValueError, match="Invalid UI probe observation"):
        validate_snapshot(snapshot)


@pytest.mark.parametrize("patch", [
    {"scanned": 1001}, {"scanned": True}, {"truncated": 1},
    {"viewport": {"width": 0, "height": 844}}, {"url": "secret-canary"},
])
def test_invalid_snapshot_rejected(patch):
    snapshot = sample()
    snapshot.update(patch)
    with pytest.raises(ValueError, match="Invalid UI probe observation"):
        validate_snapshot(snapshot)


def test_duplicate_observation_rejected():
    snapshot = sample()
    snapshot["candidates"] *= 2
    with pytest.raises(ValueError):
        validate_snapshot(snapshot)
