"""Bounded navigation frontier. No arbitrary target text in persisted summaries."""
from .http_fixture import ORIGIN, PAGES, allowed

VERSION = "fixture-frontier-v1"
MAX_PENDING = 8


def snapshot(report, queue, active=None, dialog_pending=False):
    """Pending work is a navigation task, not necessarily an undiscovered state."""
    tasks = ([active] if active is not None else []) + list(queue)
    return {
        "version": VERSION,
        "states_observed": len(report["states"]),
        "transitions_verified": len(report["transitions"]),
        "pending": [{"kind": "navigation", "path": list(path)}
                    for _, path in tasks],
        "dialog_pending": dialog_pending,
        "navigation_complete": not tasks and not dialog_pending,
    }


def validate_frontier(value, *, max_states=50, completed=False):
    if (not isinstance(value, dict) or set(value) != {
            "version", "states_observed", "transitions_verified", "pending",
            "dialog_pending", "navigation_complete"}
            or value["version"] != VERSION
            or type(value["states_observed"]) is not int
            or not 0 <= value["states_observed"] <= min(5, max_states)
            or type(value["transitions_verified"]) is not int
            or not 0 <= value["transitions_verified"] <= 8
            or type(value["dialog_pending"]) is not bool
            or type(value["navigation_complete"]) is not bool
            or not isinstance(value["pending"], list)
            or len(value["pending"]) > MAX_PENDING):
        raise ValueError("Invalid fixture frontier")
    paths = []
    for task in value["pending"]:
        if (not isinstance(task, dict) or set(task) != {"kind", "path"}
                or task["kind"] != "navigation" or not isinstance(task["path"], list)
                or len(task["path"]) > 7
                or any(not isinstance(p, str) or not allowed(p) for p in task["path"])):
            raise ValueError("Invalid pending fixture navigation")
        # This fixture has a finite graph; a path must follow its authorized links.
        prior = "/"
        for target in task["path"]:
            from urllib.parse import urlsplit
            dest = urlsplit(target).path
            if 'href="' + dest + '"' not in PAGES[prior]:
                raise ValueError("Unconnected pending path")
            prior = dest
        paths.append(tuple(task["path"]))
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate pending task")
    if value["navigation_complete"] != (not paths and not value["dialog_pending"]):
        raise ValueError("Inconsistent frontier completion")
    if value["navigation_complete"] and (
            value["states_observed"] != 5 or value["transitions_verified"] != 8):
        raise ValueError("Incomplete observed graph")
    if completed and not value["navigation_complete"]:
        raise ValueError("Completed run has pending navigation")
    return value


def validate_worker_frontier(worker, *, max_states=50, completed=False):
    value = validate_frontier(worker.get("frontier"), max_states=max_states, completed=completed)
    if (value["states_observed"] != len(worker["states"])
            or value["transitions_verified"] != len(worker["transitions"])):
        raise ValueError("Frontier does not match observed graph")
    return value
