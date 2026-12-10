"""Reusable manifest-bound static roles; no Docker or public launcher.

The trusted host must independently provision the exact OS isolation before
calling either role. Neither role opens an approval or accepts browser-supplied
configuration. The broker supervisor owns the durable lease and hard deadline.
"""
from .target_connector import Connector, ConnectorPlan
from .target_launch import LaunchPlan
from .target_lifecycle import serve_private_socket
from .target_static_gateway import read_connector_static
from .target_bridge import serve_connection

CONNECTOR_SOCKET = "/connector/transport.sock"
BROWSER_SOCKET = "/ipc/bridge.sock"


def _connector_plan(plan):
    if type(plan) is not LaunchPlan:
        raise ValueError("Verified launch plan required")
    return ConnectorPlan(plan.intent.id, plan.binding.digest, plan.binding.policy.scope,
                         plan.binding.addresses, plan.intent.max_requests)


def serve_connector(plan, *, deadline, ready):
    connector = Connector(_connector_plan(plan), deadline=deadline)
    return serve_private_socket(CONNECTOR_SOCKET, connector.serve, deadline=deadline, ready=ready)


def serve_broker(plan, *, deadline, reserve, still_valid, ready):
    _connector_plan(plan)  # Reject anything other than a validated launch plan.
    def fetch(url):
        return read_connector_static(plan.intent, url, binding=plan.binding,
                                     expected_egress_sha256=plan.binding.digest,
                                     socket_path=CONNECTOR_SOCKET, deadline=deadline,
                                     reserve=reserve, still_valid=still_valid)
    return serve_private_socket(
        BROWSER_SOCKET, lambda peer: serve_connection(peer, fetch, scope=plan.binding.policy.scope,
                                                      deadline=deadline),
        deadline=deadline, ready=ready)


def _manifest_broker_worker(plan):
    """Spawn-compatible worker. The broker reads only through its connector IPC."""
    import os
    from pathlib import Path
    import socket
    import time
    from . import m2_target_sessions as sessions

    if ({name for _, name in socket.if_nameindex()} != {"lo", "eth0"}
            or any(Path(path).exists() for path in ("/trust", "/cert"))
            or "QAFORGE_API_TOKEN" in os.environ):
        raise ValueError("Broker isolation prerequisites not met")
    def reserve(intent, url, method):
        if intent != plan.intent:
            raise ValueError("Static broker intent mismatch")
        return sessions.reserve_static(plan, url, method)

    def still_valid(intent, ordinal, url, method):
        return intent == plan.intent and sessions.still_valid_static(plan, ordinal, url, method)

    serve_broker(plan, deadline=time.monotonic() + plan.intent.seconds,
                 reserve=reserve, still_valid=still_valid,
                 ready=lambda: print("Split durable broker ready", flush=True))


def supervise_manifest_broker(plan):
    """Reusable trusted broker lifetime; no Docker, routing or public CLI.

    Host owns kernel and mount isolation. Claim exact manifest once, use the
    DB deadline and preserve terminal decisions. No fixture path/count or
    caller-provided operation. Used by the native controlled topology.
    """
    from . import m2_target_sessions as sessions
    from .m2_target_launch import claim_manifest
    from .target_lifecycle import TERMINAL_PATH, read_terminal
    from .target_session import SessionDenied
    from .target_static_gateway import supervise_session

    if type(plan) is not LaunchPlan or read_terminal(TERMINAL_PATH) is not None:
        raise SessionDenied("Fresh verified broker plan required")

    def opener(intent):
        if intent != plan.intent:
            raise SessionDenied("Manifest session mismatch")
        claimed, row = claim_manifest(plan.encode(), plan.digest)
        if claimed != plan:
            raise SessionDenied("Manifest changed")
        return row

    return supervise_session(plan.intent, _manifest_broker_worker, (plan,),
                             open_fresh=opener, close=sessions.close,
                             terminal_reason=lambda: read_terminal(TERMINAL_PATH))

def run_manifest_broker(plan):
    """Trusted reusable broker entrypoint for an already provisioned role.

    Return only committed terminal accounting for the exact manifest. The
    host still owns network isolation, terminal control, and verified cleanup.
    No fixture counts, retry, public launcher or report import here.
    """
    from . import m2_target_sessions as sessions
    from .target_deadline import Outcome
    from .target_session import SessionDenied

    outcome = supervise_manifest_broker(plan)
    if outcome not in (Outcome.COMPLETED, Outcome.CANCELLED):
        raise SessionDenied("Manifest broker did not complete or cancel")
    receipt = sessions.read_static_receipt(plan)
    if receipt["close_reason"] != outcome.value:
        raise SessionDenied("Manifest broker terminal outcome mismatch")
    return receipt
