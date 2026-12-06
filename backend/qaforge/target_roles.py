"""Reusable manifest-bound static roles; no Docker, DNS or public launcher.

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
