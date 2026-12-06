"""Bound a trusted, single child operation; inactive gateway lifecycle primitive.

This is not a network sandbox, process-tree killer or arbitrary command runner.
Only trusted, spawn-compatible Python operations with no descendants are allowed.
No target content/result is returned; the worker must not print or persist it.
"""
from enum import Enum
import math
import multiprocessing
import time
from typing import Callable


class Outcome(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    DEADLINE = "deadline"


class CleanupFailed(RuntimeError):
    pass


def _child(operation, args, marker):
    try:
        operation(*args)
    except BaseException:
        # Do not let an exception containing target content reach stderr.
        marker.value = 2
    else:
        marker.value = 1


def run_bounded(operation: Callable, args: tuple = (), *, seconds: float) -> Outcome:
    """Supervise one trusted operation in a fresh spawn child.

    Deadline begins before process startup. A timed-out process is terminated,
    then killed if needed, and reaped before a result is returned. Start/kill
    themselves depend on the OS; the bounded cleanup grace is additional.
    No pickle/result is accepted from the child, only a one-byte status marker.
    """
    if (type(seconds) not in (int, float) or not math.isfinite(seconds)
            or not 0.1 <= seconds <= 60 or type(args) is not tuple or not callable(operation)):
        raise ValueError("Invalid bounded operation")
    context = multiprocessing.get_context("spawn")
    marker = context.RawValue("B", 0)
    process = context.Process(target=_child, args=(operation, args, marker), daemon=True)
    deadline = time.monotonic() + seconds
    started = False
    try:
        process.start()
        started = True
        process.join(max(0.0, deadline - time.monotonic()))
        if process.is_alive() or time.monotonic() >= deadline:
            return Outcome.DEADLINE
        return Outcome.COMPLETED if process.exitcode == 0 and marker.value == 1 else Outcome.FAILED
    finally:
        if started:
            if process.is_alive():
                process.terminate()
                process.join(0.25)
            if process.is_alive():
                process.kill()
                process.join(1.0)
            if process.is_alive():
                raise CleanupFailed("Bounded child could not be reaped")
            process.join()
        process.close()
