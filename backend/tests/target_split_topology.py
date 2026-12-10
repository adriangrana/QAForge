"""Disposable split-topology acceptance, never a production launcher.

Logical reviewed public IPv4 is mapped to a private fixture address only at
the test transport socket boundary. The actual TCP/TLS connection crosses the
kernel-filtered connector network; there is no public routing or DNS.
"""
import os
from pathlib import Path
import socket
import ssl
import sys
import time
from types import SimpleNamespace
from uuid import UUID

from qaforge.target_authorization import ReadPolicy
from qaforge.target_bridge import serve_connection
from qaforge.target_connector import Connector, ConnectorPlan
from qaforge.target_deadline import Outcome, run_bounded
from qaforge.target_egress import EgressBinding
from qaforge.target_session import SessionDenied, SessionIntent
from qaforge.target_scope import ProposedReadScope
from qaforge.lab_profile import profile_for, lab_scope
from qaforge.target_runtime import PLAN_PATH, load_manifest
from qaforge.target_lifecycle import TERMINAL_PATH, read_terminal
from qaforge.target_roles import serve_broker, serve_connector, run_manifest_broker
from qaforge.target_static_gateway import read_connector_static, supervise_session
from target_pipeline_broker import ORIGIN, SCOPE, HOME, CATALOG, IPC_PATH

CONNECTOR_PATH = "/connector/transport.sock"
LOGICAL_IP = "1.1.1.1"
LAB_SCOPE = ProposedReadScope(ORIGIN, ("/", "/catalog", "/orders", "/support"))


def identities(values):
    project, environment, target, session = map(UUID, values[:4])
    policy = ReadPolicy(project, environment, SCOPE, 2)
    assert project == environment and policy.digest == values[4]
    intent = SessionIntent(session, project, environment, target, policy.digest, 2, 35)
    binding = EgressBinding(target, policy, (LOGICAL_IP,))
    return intent, binding


def no_credentials():
    assert not any(name.startswith("QAFORGE_DB_") for name in os.environ)
    assert "QAFORGE_API_TOKEN" not in os.environ


def upstream(clean=False):
    from target_firewall_control import assert_unprivileged
    assert_unprivileged()
    no_credentials()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("/cert/cert.pem", "/cert/key.pem")
    names = []
    context.set_servername_callback(lambda sock, name, ctx: names.append(name))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("0.0.0.0", 443))
        listener.listen(2)
        listener.settimeout(80)
        print("Split TLS upstream ready", flush=True)
        for path, status, body in (("/", b"200 OK", HOME), ("/catalog", b"200 OK" if clean else b"404 Not Found", CATALOG)):
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(5)
                with context.wrap_socket(peer, server_side=True) as tls:
                    raw = bytearray()
                    while b"\r\n\r\n" not in raw and len(raw) < 8192:
                        part = tls.recv(1024)
                        if not part:
                            break
                        raw.extend(part)
                    assert raw.startswith(f"GET {path} HTTP/1.1\r\n".encode("ascii"))
                    assert b"Host: example.com\r\n" in raw
                    assert b"Cookie:" not in raw and b"Authorization:" not in raw
                    tls.sendall(b"HTTP/1.1 " + status + b"\r\nContent-Type: text/html; charset=utf-8\r\n"
                                + b"Content-Length: " + str(len(body)).encode("ascii")
                                + b"\r\nConnection: close\r\nSet-Cookie: fixture=canary\r\nX-Fixture-Private: canary\r\n\r\n" + body)
            print("Split upstream completed one approved TLS read", flush=True)
    assert names == ["example.com", "example.com"]
    print("Split upstream verified two exact GETs and TLS SNI", flush=True)


def connector_worker(intent, binding, actual, canary, terminal=None, manifest=None):
    from target_firewall_control import assert_unprivileged, fixture_address, blocked, tcp
    from qaforge import target_transport as transport
    assert_unprivileged()
    no_credentials()
    assert not Path("/ipc/bridge.sock").exists() and not Path("/cert/key.pem").exists()
    assert fixture_address(actual) == actual and fixture_address(canary) == canary and actual != canary
    # Positive canary baseline was verified by the host in this namespace
    # before installing the independent kernel policy.
    for _ in range(3):
        blocked(tcp, canary, 443)
    context = ssl.create_default_context(cafile="/trust/cert.pem")
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    dials = []

    class FixtureSocket(socket.socket):
        def connect(self, address):
            assert address == (LOGICAL_IP, 443)
            dials.append(address)
            # Real TCP to a separate private TLS server, NOT loopback.
            return super().connect((actual, 443))

    def no_dns(*args, **kwargs):
        raise AssertionError("Connector attempted name resolution")

    transport.socket = SimpleNamespace(socket=FixtureSocket, AF_INET=socket.AF_INET,
                                       SOCK_STREAM=socket.SOCK_STREAM)
    transport.ssl.create_default_context = lambda: context
    socket.getaddrinfo = no_dns
    plan = ConnectorPlan(intent.id, binding.digest, binding.policy.scope, binding.addresses, intent.max_requests)
    deadline = time.monotonic() + 40
    if terminal is not None:
        assert read_terminal(TERMINAL_PATH) is None
        assert manifest is not None and manifest.intent == intent and manifest.binding == binding
        reason = serve_connector(manifest, deadline=deadline,
                                 ready=lambda: print("Split restricted connector ready", flush=True))
        if terminal == "operator":
            assert reason in ("completed", "cancelled")
            terminal = reason
        else:
            assert reason == terminal
    else:
        connector = Connector(plan, deadline=deadline)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(CONNECTOR_PATH)
            os.chmod(CONNECTOR_PATH, 0o600)
            listener.listen(1)
            print("Split restricted connector ready", flush=True)
            for _ in range(2):
                listener.settimeout(max(0.1, deadline-time.monotonic()))
                peer, _ = listener.accept()
                with peer:
                    connector.serve(peer)
    # Counts below are assertions of this synthetic acceptance, never a service stop condition.
    operator_cancel = (terminal == "cancelled" and manifest is not None
                       and profile_for(manifest.binding.policy.scope.origin) is not None)
    expected = len(dials) if operator_cancel else (1 if terminal == "cancelled" else (manifest.max_pages if manifest is not None else 2))
    assert not operator_cancel or 0 <= expected <= manifest.max_pages
    assert dials == [(LOGICAL_IP, 443)] * expected
    print(f"Split connector verified {expected} pinned TLS dials; kernel canary blocked", flush=True)


def broker_worker(intent, binding, connections=4, manifest=None):
    from qaforge import m2_target_sessions as sessions
    from qaforge import target_static_gateway as gateway
    assert set(name for _, name in socket.if_nameindex()) == {"lo", "eth0"}
    assert not Path("/trust/cert.pem").exists() and not Path("/cert/key.pem").exists()
    def no_direct(*args, **kwargs):
        raise AssertionError("Forbidden direct transport fallback")
    gateway._read_pinned = no_direct
    deadline = time.monotonic() + 30
    def fetch(url):
        return read_connector_static(intent, url, binding=binding,
                expected_egress_sha256=binding.digest, socket_path=CONNECTOR_PATH,
                deadline=deadline, reserve=sessions.reserve, still_valid=sessions.still_valid)
    if connections is None:
        assert manifest is not None and manifest.intent == intent and manifest.binding == binding
        serve_broker(manifest, deadline=deadline, reserve=sessions.reserve, still_valid=sessions.still_valid,
                     ready=lambda: print("Split durable broker ready", flush=True))
    else:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(IPC_PATH)
            os.chmod(IPC_PATH, 0o600)
            listener.listen(2)
            print("Split durable broker ready", flush=True)
            for _ in range(connections):
                listener.settimeout(max(0.1, deadline-time.monotonic()))
                peer, _ = listener.accept()
                with peer:
                    serve_connection(peer, fetch, scope=SCOPE, deadline=deadline)


def broker(intent, binding, manifest=None, expected_terminal='completed'):
    from qaforge import m2_target_sessions as sessions
    from qaforge.project_policy import DEFAULT_PROJECT
    assert (intent.project_id != DEFAULT_PROJECT or
            (manifest is not None and profile_for(manifest.binding.policy.scope.origin) is not None))
    assert os.environ["QAFORGE_DB_NAME"] == "qaforge"
    if manifest is None:
        result = supervise_session(intent, broker_worker, (intent,binding,4,None),
                                   open_fresh=sessions.open_fresh_session, close=sessions.close)
        row = sessions.open_session(intent)
    else:
        assert manifest.intent == intent and manifest.binding == binding
        row = run_manifest_broker(manifest)
        assert row["schema"] == "qaforge-static-broker-receipt-v1"
        assert row["session_id"] == str(intent.id) and row["manifest_sha256"] == manifest.digest
        result = Outcome(row["close_reason"])
    operator = expected_terminal == "operator"
    if operator:
        assert result in (Outcome.COMPLETED, Outcome.CANCELLED), result.value
        expected_terminal = result.value
    else:
        assert result is Outcome(expected_terminal), result.value
    expected = row["requests_used"] if operator and expected_terminal == "cancelled" else (1 if expected_terminal == "cancelled" else (manifest.max_pages if manifest is not None else 2))
    assert not operator or 0 <= expected <= manifest.max_pages
    assert row["requests_used"] == expected and row["close_reason"] == expected_terminal
    if manifest is None:
        assert row["closed_at"] is not None
    try:
        sessions.open_fresh_session(intent)
    except SessionDenied:
        pass
    else:
        raise AssertionError("Closed session relaunched")
    print(f"Split durable broker: exactly {expected} reservations; session closed ({expected_terminal})", flush=True)


def main():
    args = sys.argv[1:]
    if args in (["upstream"], ["upstream-clean"]):
        upstream(clean=args == ["upstream-clean"])
    elif len(args) == 8 and args[0] == "connector":
        intent, binding = identities(args[1:6])
        outcome = run_bounded(connector_worker, (intent,binding,args[6],args[7]), seconds=45)
        assert outcome is Outcome.COMPLETED, outcome.value
    elif len(args) == 6 and args[0] == "broker":
        broker(*identities(args[1:]))
    elif len(args) in (2, 5) and args[0] in ("lab-manifest-broker", "lab-manifest-connector"):
        plan = load_manifest(PLAN_PATH, args[1])
        profile = profile_for(plan.binding.policy.scope.origin)
        expected_scope = LAB_SCOPE if profile is None else lab_scope(profile)
        assert (plan.binding.policy.scope == expected_scope and plan.binding.addresses == (LOGICAL_IP,)
                and plan.intent.max_requests == plan.max_pages == 4
                and plan.intent.seconds == 35 and plan.start_path == "/")
        if args[0] == "lab-manifest-broker" and len(args) == 2:
            broker(plan.intent, plan.binding, manifest=plan,
                   expected_terminal="operator" if profile is not None else "completed")
        elif args[0] == "lab-manifest-connector" and len(args) == 5 and args[4] == ("operator" if profile is not None else "completed"):
            outcome = run_bounded(connector_worker, (plan.intent, plan.binding, args[2], args[3], args[4], plan), seconds=45)
            assert outcome is Outcome.COMPLETED, outcome.value
        else:
            raise SystemExit("Invalid lab manifest fixture role")
    elif len(args) in (2, 4, 5) and args[0] in ("manifest-broker", "manifest-connector", "manifest-cancel-broker"):
        plan = load_manifest(PLAN_PATH, args[1])
        # These fixture-only entrypoints still have the existing controlled
        # TLS upstream and two-document contract, never a public target.
        assert (plan.binding.policy.scope == SCOPE and plan.binding.addresses == (LOGICAL_IP,)
                and plan.intent.max_requests == plan.max_pages == 2
                and plan.intent.seconds in (20, 35) and plan.start_path == "/")
        if args[0] in ("manifest-broker", "manifest-cancel-broker") and len(args) == 2:
            broker(plan.intent, plan.binding, manifest=plan,
                   expected_terminal="cancelled" if args[0] == "manifest-cancel-broker" else "completed")
        elif args[0] == "manifest-connector" and len(args) in (4, 5):
            terminal = args[4] if len(args) == 5 else "completed"
            assert terminal in ("completed", "cancelled")
            outcome = run_bounded(connector_worker, (plan.intent,plan.binding,args[2],args[3],terminal,plan), seconds=45)
            assert outcome is Outcome.COMPLETED, outcome.value
        else:
            raise SystemExit("Invalid manifest fixture role")
    elif len(args) == 2 and args[0] == "baseline":
        from target_firewall_control import assert_unprivileged, fixture_address, tcp
        assert_unprivileged()
        tcp(fixture_address(args[1]), 443)
        print("Split canary reachable before firewall", flush=True)
    else:
        raise SystemExit("Invalid split fixture operation")


if __name__ == "__main__":
    main()
