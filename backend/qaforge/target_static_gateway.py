"""Trusted static read composition; never an exposed API or live run launcher.

The caller owns the isolated process/network configuration and trusted callbacks.
Only UTF-8 HTML from a verified transport is eligible for a static document.
"""
from dataclasses import asdict
import time

from .target_bridge import Document
from .target_connector import ConnectorPlan, request_pinned
from .target_deadline import Outcome, run_bounded
from .target_egress import EgressBinding, EgressDenied
from .target_gateway import PinnedRequest
from .target_session import SessionDenied, SessionIntent, instant
from .target_session_read import read_durable
from .target_transport import ReadResponse, _read_pinned


def _html_transport(request):
    return _read_pinned(request, require_html=True)


def read_static(intent, url, *, reserve, still_valid, resolve, transport=_html_transport):
    response = read_durable(intent, url, reserve=reserve, still_valid=still_valid,
                            resolve=resolve, transport=transport)
    return Document(response.status, response.body)


def _check_binding(intent, url, binding, expected_egress_sha256):
    if (type(intent) is not SessionIntent or type(binding) is not EgressBinding
            or type(expected_egress_sha256) is not str or binding.digest != expected_egress_sha256
            or binding.target_id != intent.target_id
            or binding.policy.project_id != intent.project_id
            or binding.policy.environment_id != intent.environment_id
            or binding.policy.digest != intent.policy_sha256
            or intent.max_requests > binding.policy.max_requests
            or not binding.policy.scope.matches(url, "GET")):
        raise EgressDenied("Session outside reviewed egress binding")


def read_bound_static(intent, url, *, binding: EgressBinding, expected_egress_sha256: str,
                      reserve, still_valid):
    """Inactive trusted gateway entrypoint; bind the reviewed address set to the session.

    The expected digest must come from an independently trusted launch plan.
    Neither this digest nor the binding is proof of target ownership or a
    replacement for OS-level egress enforcement. No live launcher uses it yet.
    """
    _check_binding(intent, url, binding, expected_egress_sha256)

    def guarded_transport(request):
        if (type(request) is not PinnedRequest or not binding.permits_dial(
                request.hostname, request.address, request.path, request.port, request.method)):
            raise EgressDenied("Pinned request outside egress binding")
        return _html_transport(request)

    return read_static(intent, url, reserve=reserve, still_valid=still_valid,
                       resolve=binding.resolve, transport=guarded_transport)


def read_connector_static(intent, url, *, binding: EgressBinding, expected_egress_sha256: str,
                          socket_path, deadline, reserve, still_valid):
    """Inactive split transport: only the trusted control plane sees DB and DNS.

    The launcher provisions the exact same immutable plan in a fresh connector
    process, with private socket access and independently enforced kernel egress.
    Never mount this socket in Chromium. A missing connector fails closed.
    """
    _check_binding(intent, url, binding, expected_egress_sha256)
    plan = ConnectorPlan(intent.id, binding.digest, binding.policy.scope, binding.addresses,
                         intent.max_requests)

    def send_reserved(ordinal, request):
        if (type(request) is not PinnedRequest or not binding.permits_dial(
                request.hostname, request.address, request.path, request.port, request.method)):
            raise EgressDenied("Pinned request outside egress binding")
        doc = request_pinned(socket_path, plan, ordinal, request.address, request.path,
                             deadline=deadline)
        return ReadResponse(doc.status, doc.html)

    response = read_durable(intent, url, reserve=reserve, still_valid=still_valid,
                            resolve=binding.resolve, reserved_transport=send_reserved)
    return Document(response.status, response.body)


def supervise_session(intent, operation, args=(), *, open_fresh, close, terminal_reason=None):
    """Fresh durable binding, monotonic child deadline and terminal accounting.

    No operation or args may originate from the browser. The trusted operation
    must have no descendants. Closing/revoking the DB row prevents future
    admission/release; this supervisor does not immediately interrupt in-flight
    reads on revocation. Optional trusted terminal_reason is consulted only
    after a successful child exit; failure or timeout cannot become success.
    Failed cleanup/close is an error, never a success.
    """
    if (type(intent) is not SessionIntent or not callable(operation) or type(args) is not tuple
            or (terminal_reason is not None and not callable(terminal_reason))):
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
            observed = run_bounded(operation, args, seconds=remaining)
            if observed is Outcome.COMPLETED and terminal_reason is not None:
                reason = terminal_reason()
                if type(reason) is not str or reason not in ("completed", "failed", "cancelled"):
                    raise SessionDenied("Trusted terminal decision missing or invalid")
                outcome = Outcome(reason)
            else:
                outcome = observed
        return outcome
    finally:
        close(intent, outcome.value if outcome in (Outcome.COMPLETED, Outcome.CANCELLED) else "failed")
