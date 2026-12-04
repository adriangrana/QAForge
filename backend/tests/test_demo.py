import os
from pathlib import Path

import pytest

from qaforge.demo import ORIGIN, TRAP, fingerprint, permitted, run_demo


def test_scope():
    assert permitted(ORIGIN + "/")
    for url in (TRAP, ORIGIN + "/unknown", ORIGIN + "/?q=1", ORIGIN + "/#x", "file:///etc/passwd"):
        assert not permitted(url)


def test_fingerprint():
    assert fingerprint(ORIGIN, "Home", ["b", "a", "a"], []) == fingerprint(ORIGIN, "Home", ["a", "b"], [])
    assert fingerprint(ORIGIN, "Home", [], []) != fingerprint(ORIGIN, "Modal", [], [])
    assert fingerprint(ORIGIN, "Home", [], []) != fingerprint(ORIGIN, "Home", [], ["error"])


def test_invalid_budget():
    with pytest.raises(ValueError):
        run_demo(max_actions=0)


@pytest.fixture
def settings():
    return {"executable": os.environ.get("QAFORGE_CHROMIUM"),
            "allow_unsandboxed_fixture": os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1"}


def test_defective(settings, tmp_path):
    result = run_demo(**settings, screenshot=tmp_path / "fixture.png")
    assert result["status"] == "completed", result
    assert len(result["states"]) == 3
    assert len(result["transitions"]) == 5
    assert result["actions"] == 5
    assert len(result["findings"]) == 1
    finding = result["findings"][0]
    assert finding["classification"] == "confirmed"
    assert finding["actual"] == ["Fixture status initialization failed"]
    assert finding["replays"] == [finding["actual"], finding["actual"]]
    assert (tmp_path / "fixture.png").is_file()
    assert result["requests"] == 0
    assert result["denials"] == [{"source": "action", "reason": "outside fixture allowlist"}]


def test_clean(settings):
    result = run_demo(**settings, defective=False)
    assert result["status"] == "completed", result
    assert len(result["states"]) == 3
    assert len(result["transitions"]) == 5
    assert result["findings"] == []
    assert result["actions"] == 3


def test_budget(settings):
    result = run_demo(**settings, max_actions=2)
    assert result["status"] == "budget_exhausted"
    assert result["actions"] == 2
    assert len(result["states"]) == 2


def test_state_budget(settings):
    result = run_demo(**settings, max_states=1)
    assert result["status"] == "budget_exhausted"
    assert len(result["states"]) == 1


def test_cancel(settings, tmp_path):
    flag = tmp_path / "stop"
    flag.touch()
    result = run_demo(**settings, cancel_file=flag)
    assert result["status"] == "cancelled"
    assert result["actions"] == 0


def test_replay_budget_does_not_confirm(settings):
    result = run_demo(**settings, max_actions=4)
    assert result["status"] == "budget_exhausted"
    assert result["findings"][0]["classification"] == "suspected"
    assert len(result["findings"][0]["replays"]) == 1
