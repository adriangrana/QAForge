"""Trusted static read composition; never an exposed API or live run launcher.

The caller owns the isolated process/network configuration and trusted callbacks.
Only UTF-8 HTML from a verified transport is eligible for a static document.
"""
from dataclasses import asdict
import time

from .target_bridge import Document
from .target_deadline import Outcome, run_bounded
from .target_session import SessionDenied, SessionIntent, instant
from .target_session_read import read_durable
from .target_transport import _read_pinned


def _html_transport(request):
    return _read_pinned(request, require_html=True)


def read_static(intent, url, *, reserve, still_valid, resolve, transport=_html_transport):
    response = read_durable(intent, url, reserve=reserve, still_valid=still_valid,
                            resolve=resolve, transport=transport)
    return Document(response.status, response.body)


def supervise_session(intent, operation, args=(), *, open_fresh, close):
    """Fresh durable binding, monotonic child deadline and terminal accounting.

    No operation or args may originate from the browser. The trusted operation
    must have no descendants. Closing/revoking the DB row prevents future
    admission/release; this supervisor does not immediately interrupt in-flight
    reads on revocation. Failed cleanup/close is an error, never a success.
    """
    if type(intent) is not SessionIntent or not callable(operation) or type(args) is not tuple:
        raise SessionDenied("Invalid supervised session")
    started = time.monotonic()
    row = open_fresh(intent)
    outcome = Outcome.FAILED
    try:
        if (any(row[key] != value for key, value in asdict(intent).items())
                or row["requests_used"] != 0 or row["closed_at"] is not None
                or row["close_reason"] is not None):
            raise SessionDenied("Invalid fresh session")
        lifetime = (instant(row["deadline_at"]) - instant(row["created_at"])).total_seconds()
        if not 0 < lifetime <= intent.seconds:
            raise SessionDenied("Invalid session deadline")
        remaining = lifetime - (time.monotonic() - started)
        if remaining < 0.1:
            outcome = Outcome.DEADLINE
        else:
            outcome = run_bounded(operation, args, seconds=remaining)
        return outcome
    finally:
        close(intent, "completed" if outcome is Outcome.COMPLETED else "failed")
