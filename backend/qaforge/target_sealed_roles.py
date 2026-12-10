"""Disconnected role integration: real private IPC, deliberately no transport or ledger.

This module is not a public launcher. All three role processes require sealed
namespaces, no capabilities, no credentials and only their own private mounts.
The production connector/broker implementations are reused with fixed refusal
callbacks; no caller can opt in to transport or durable admission here.
"""
import json
from pathlib import Path
import sys
import time

from .target_bridge import BridgeDenied, request_document
from .target_connector import Connector, ConnectorDenied, request_pinned
from .target_lifecycle import serve_private_socket
from .target_roles import CONNECTOR_SOCKET, BROWSER_SOCKET, _connector_plan, serve_broker
from .target_runtime import PLAN_PATH, load_manifest, require_isolated_browser
from .target_sealed_runtime import PRIVATE_DIRS, UID, sealed_namespace

ROLE_DIRS = {
    "connector": frozenset(("/plan", "/connector")),
    "broker": frozenset(("/plan", "/connector", "/ipc")),
    "browser": frozenset(("/plan", "/ipc")),
}


def _role_plan(role, digest, expected=None):
    if role not in ROLE_DIRS or (role == "connector") != (expected is not None):
        raise ValueError("Invalid sealed role identity")
    namespace = sealed_namespace(uid=UID, expected=expected)
    present = frozenset(path for path in PRIVATE_DIRS if Path(path).exists())
    if (present != ROLE_DIRS[role]
            or any(not Path(path).is_dir() for path in present)
            or any(Path(path).exists() for path in ("/cert", "/trust"))):
        raise ValueError("Unexpected sealed role mounts")
    if role == "browser":
        require_isolated_browser()
    return load_manifest(PLAN_PATH, digest), namespace


def _deny_transport(*args):
    print("Sealed connector transport denied", flush=True)
    raise ConnectorDenied("Sealed transport disabled")


def _deny_reservation(*args):
    print("Sealed broker reservation denied", flush=True)
    raise ValueError("Sealed durable admission disabled")


def _deny_liveness(*args):
    raise ValueError("Sealed session does not exist")


def _expect_denied(operation, error, message):
    try:
        operation()
    except error as exc:
        # A missing socket, timeout or malformed response is not a successful
        # negative test. Require the exact protocol-level denial.
        if str(exc) != message:
            raise
    else:
        raise ValueError("Sealed request unexpectedly succeeded")


def probe_connector(plan, *, deadline):
    binding = _connector_plan(plan)
    _expect_denied(lambda: request_pinned(
        CONNECTOR_SOCKET, binding, 1, binding.addresses[0], plan.start_path,
        deadline=deadline), ConnectorDenied, "Connector request denied")


def probe_browser(plan, *, deadline):
    _expect_denied(lambda: request_document(
        BROWSER_SOCKET, plan.binding.policy.scope.origin + plan.start_path,
        deadline=deadline), BridgeDenied, "Bridge request denied")


def run_connector(digest, expected):
    plan, namespace = _role_plan("connector", digest, expected)
    # Fixed provisioning deadline, not a durable session lifetime.
    deadline = time.monotonic() + 90
    connector = Connector(_connector_plan(plan), deadline=deadline, fetch=_deny_transport)
    serve_private_socket(
        CONNECTOR_SOCKET, connector.serve, deadline=deadline,
        ready=lambda: print("Sealed connector ready " + namespace, flush=True))


def run_broker(digest):
    plan, namespace = _role_plan("broker", digest)
    probe_connector(plan, deadline=time.monotonic() + 5)
    serve_broker(
        plan, deadline=time.monotonic() + 90,
        reserve=_deny_reservation, still_valid=_deny_liveness,
        ready=lambda: print("Sealed broker ready " + namespace, flush=True))


def run_browser(digest):
    plan, namespace = _role_plan("browser", digest)
    probe_browser(plan, deadline=time.monotonic() + 5)
    return {"schema": "qaforge-sealed-browser-probe-v1",
            "manifest_sha256": plan.digest, "namespace": namespace,
            "reservation_denied": True, "external_execution": False}


def main():
    try:
        args = sys.argv[1:]
        if len(args) == 3 and args[0] == "connector":
            run_connector(args[1], args[2])
        elif len(args) == 2 and args[0] == "broker":
            run_broker(args[1])
        elif len(args) == 2 and args[0] == "browser":
            print(json.dumps(run_browser(args[1]), sort_keys=True, separators=(",", ":")))
        else:
            raise ValueError("Unsupported sealed role operation")
    except Exception:
        print("Sealed role integration denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
