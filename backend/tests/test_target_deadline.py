import multiprocessing
import os
import signal
import time

import pytest
from qaforge.target_deadline import Outcome, run_bounded


def succeed():
    return None


def fail():
    raise ValueError("private-canary")


def abrupt_exit():
    os._exit(0)  # No successful completion marker.


def block():
    time.sleep(20)


def resist_termination():
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(20)


def test_normal_child():
    assert run_bounded(succeed, seconds=5) == Outcome.COMPLETED


def test_failure_is_sanitized(capfd):
    assert run_bounded(fail, seconds=5) == Outcome.FAILED
    assert "private-canary" not in capfd.readouterr().err


def test_missing_marker_is_not_success():
    assert run_bounded(abrupt_exit, seconds=5) == Outcome.FAILED


@pytest.mark.parametrize("operation", [block, resist_termination])
def test_deadline_reaps_real_child(operation):
    before = {p.pid for p in multiprocessing.active_children()}
    started = time.monotonic()
    assert run_bounded(operation, seconds=1) == Outcome.DEADLINE
    assert time.monotonic() - started < 5
    assert {p.pid for p in multiprocessing.active_children()} == before


@pytest.mark.parametrize("seconds", [True, 0, -1, 0.01, 61, float("nan"), float("inf"), "1"])
def test_invalid_deadline(seconds):
    with pytest.raises(ValueError):
        run_bounded(succeed, seconds=seconds)
