"""Bounded structured activity protocol for the fixed fixture only."""
import json

from .http_fixture import allowed, ORIGIN
from .form_contract import FORM_ROUTE
from .semantic import DIALOG_URL

PREFIX = "QAFORGE_ACTIVITY "
MAX_EVENTS = 400
MAX_INPUT = 256 * 1024
KINDS = {"navigation_started", "navigation_verified", "state_discovered",
         "anomaly_detected", "replay_started", "replay_observed",
         "finding_confirmed", "finding_diverged", "run_finished"}
FORM_KINDS = {"form_case_started", "form_submitted", "form_finding_confirmed"}
SEMANTIC_KINDS = {"semantic_action_started", "semantic_action_verified"}
KINDS.update(FORM_KINDS | SEMANTIC_KINDS)
STATUSES = {"completed", "failed", "cancelled", "budget_exhausted"}


def validate(event):
    if not isinstance(event, dict) or set(event) != {
        "sequence", "kind", "url", "http_status", "attempt", "actions", "status"
    }:
        raise ValueError("Invalid activity shape")
    if type(event["sequence"]) is not int or not 1 <= event["sequence"] <= MAX_EVENTS:
        raise ValueError("Invalid activity sequence")
    kind = event["kind"]
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValueError("Invalid activity kind")
    url = event["url"]
    if kind == "run_finished":
        if url is not None or event["status"] not in STATUSES:
            raise ValueError("Invalid terminal activity")
    elif kind in SEMANTIC_KINDS:
        if url != DIALOG_URL or event["status"] is not None or event["attempt"] is not None or event["http_status"] is not None:
            raise ValueError("Invalid semantic activity scope")
    elif kind in FORM_KINDS:
        if url != ORIGIN + FORM_ROUTE or event["status"] is not None:
            raise ValueError("Invalid form activity scope")
    elif not isinstance(url, str) or not allowed(url) or event["status"] is not None:
        raise ValueError("Invalid activity scope")
    status = event["http_status"]
    if status is not None and (type(status) is not int or not 100 <= status <= 599):
        raise ValueError("Invalid HTTP status")
    attempt = event["attempt"]
    if attempt is not None and (type(attempt) is not int or attempt not in (1, 2)):
        raise ValueError("Invalid attempt")
    if type(event["actions"]) is not int or not 0 <= event["actions"] <= 100:
        raise ValueError("Invalid action count")
    return event


class Activity:
    def __init__(self, sink=None):
        self.sink = sink
        self.sequence = 0

    def emit(self, kind, actions, *, url=None, http_status=None, attempt=None, status=None):
        if self.sink is None:
            return
        self.sequence += 1
        event = validate({"sequence": self.sequence, "kind": kind, "url": url,
                          "http_status": http_status, "attempt": attempt,
                          "actions": actions, "status": status})
        self.sink(event)


def stdout_event(event):
    print(PREFIX + json.dumps(event, separators=(",", ":")), flush=True)
