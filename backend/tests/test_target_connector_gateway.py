"""Control-plane composition with a real private socket, synthetic DNS and ledger."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import multiprocessing
import ssl
import subprocess
from types import SimpleNamespace
import socket
import time
from uuid import UUID

import pytest
from qaforge import target_static_gateway as gateway
from qaforge.target_authorization import ReadPolicy
from qaforge.target_bridge import Document
from qaforge.target_connector import Connector, ConnectorPlan
from qaforge.target_egress import EgressBinding, EgressDenied
from qaforge.target_gateway import AdmissionDenied
from qaforge.target_scope import ProposedReadScope
from qaforge.target_session import SessionIntent

POLICY = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope("https://example.com", ("/", "/catalog")), 2)
BINDING = EgressBinding(UUID(int=3), POLICY, ("1.1.1.1",))
INTENT = SessionIntent(UUID(int=4), POLICY.project_id, POLICY.environment_id, BINDING.target_id, POLICY.digest, 2, 10)
PLAN = ConnectorPlan(INTENT.id, BINDING.digest, POLICY.scope, BINDING.addresses, INTENT.max_requests)
URL = "https://example.com/catalog"


def lookup(*args):
    assert args[0] == "example.com."
    return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("1.1.1.1", 443))]


def run(path, **kwargs):
    return gateway.read_connector_static(INTENT, URL, binding=BINDING,
                expected_egress_sha256=BINDING.digest, socket_path=str(path),
                deadline=time.monotonic()+3, **kwargs)


@pytest.mark.parametrize("release", [True, False])
def test_reserved_ordinal_crosses_private_socket(monkeypatch, tmp_path, release):
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(gateway, "_read_pinned", lambda *a, **k:pytest.fail("direct fallback"))
    events = []
    def reserve(*args):
        assert args == (INTENT, URL, "GET")
        events.append("reserve")
        return 2
    checks = iter((True, release))
    def still_valid(*args):
        assert args == (INTENT, 2, URL, "GET")
        events.append("check")
        return next(checks)
    def fetch(*args):
        assert args == ("example.com", "1.1.1.1", "/catalog")
        events.append("connector")
        return Document(404,b"fixture")
    path = tmp_path/"connector.sock"
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        listener.listen(1)
        listener.settimeout(4)
        connector = Connector(PLAN,deadline=time.monotonic()+5,fetch=fetch)
        def serve():
            peer,_ = listener.accept()
            with peer:
                connector.serve(peer)
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker = pool.submit(serve)
            if release:
                assert run(path,reserve=reserve,still_valid=still_valid) == Document(404,b"fixture")
            else:
                with pytest.raises(AdmissionDenied):
                    run(path,reserve=reserve,still_valid=still_valid)
            worker.result(timeout=5)
    assert events == ["reserve","check","connector","check"]


def test_connector_failure_never_falls_back(monkeypatch,tmp_path):
    monkeypatch.setattr(socket,"getaddrinfo",lookup)
    monkeypatch.setattr(gateway,"_read_pinned",lambda *a,**k:pytest.fail("direct fallback"))
    with pytest.raises(AdmissionDenied):
        run(tmp_path/"absent",reserve=lambda *a:1,still_valid=lambda *a:True)


def test_liveness_denial_never_contacts_connector(monkeypatch,tmp_path):
    monkeypatch.setattr(socket,"getaddrinfo",lookup)
    monkeypatch.setattr(gateway,"request_pinned",lambda *a,**k:pytest.fail("connector unexpectedly called"))
    with pytest.raises(AdmissionDenied):
        run(tmp_path/"unused",reserve=lambda *a:1,still_valid=lambda *a:False)


def test_binding_mismatch_never_reserves(tmp_path):
    with pytest.raises(EgressDenied):
        gateway.read_connector_static(replace(INTENT,target_id=UUID(int=99)),URL,
            binding=BINDING,expected_egress_sha256=BINDING.digest,socket_path=str(tmp_path/"unused"),
            deadline=time.monotonic()+3,reserve=lambda *a:pytest.fail("unexpected reserve"),
            still_valid=lambda *a:pytest.fail("unexpected check"))


def _tls_connector_process(ipc, cert, key, ready):
    """Test-only numeric socket mapping; no public network traffic."""
    from qaforge import target_transport as transport
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert, key)
    client_context = ssl.create_default_context(cafile=cert)
    assert client_context.check_hostname and client_context.verify_mode == ssl.CERT_REQUIRED
    sni = []
    server_context.set_servername_callback(lambda sock, name, ctx: sni.append(name))
    dials = []
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as upstream, \
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        upstream.bind(("127.0.0.1", 0))
        upstream.listen(1)
        upstream.settimeout(5)
        local = upstream.getsockname()

        class FixtureSocket(socket.socket):
            def connect(self, address):
                assert address == ("1.1.1.1", 443)
                dials.append(address)
                return super().connect(local)

        def serve_tls():
            raw, _ = upstream.accept()
            with raw:
                raw.settimeout(5)
                with server_context.wrap_socket(raw, server_side=True) as tls:
                    request = bytearray()
                    while b"\r\n\r\n" not in request and len(request) < 8192:
                        part = tls.recv(1024)
                        if not part:
                            break
                        request.extend(part)
                    assert request.startswith(b"GET /catalog HTTP/1.1\r\n")
                    assert b"Host: example.com\r\n" in request
                    assert b"Cookie:" not in request and b"Authorization:" not in request
                    tls.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Type: text/html; charset=utf-8\r\n"
                                b"Content-Length: 7\r\nConnection: close\r\nSet-Cookie: fixture=canary\r\n\r\nfixture")

        def no_dns(*args, **kwargs):
            raise AssertionError("Connector must not resolve DNS")

        # Only the test transport's final numeric socket destination is mapped.
        transport.socket = SimpleNamespace(socket=FixtureSocket, AF_INET=socket.AF_INET,
                                           SOCK_STREAM=socket.SOCK_STREAM)
        transport.ssl.create_default_context = lambda: client_context
        socket.getaddrinfo = no_dns
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(serve_tls)
            connector = Connector(PLAN, deadline=time.monotonic()+10)
            listener.bind(ipc)
            listener.listen(1)
            listener.settimeout(5)
            ready.set()
            peer, _ = listener.accept()
            with peer:
                connector.serve(peer)
            task.result(timeout=6)
    assert sni == ["example.com"] and dials == [("1.1.1.1", 443)]


def test_separate_tls_connector_process(monkeypatch, tmp_path):
    cert, key = tmp_path/"cert.pem", tmp_path/"key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=example.com", "-addext", "subjectAltName=DNS:example.com",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True, timeout=15)
    path = tmp_path/"connector.sock"
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    child = context.Process(target=_tls_connector_process, args=(str(path), str(cert), str(key), ready))
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(gateway, "_read_pinned", lambda *a, **k:pytest.fail("direct fallback"))
    child.start()
    try:
        assert ready.wait(5)
        assert run(path, reserve=lambda *a:1, still_valid=lambda *a:True) == Document(404,b"fixture")
        child.join(6)
        assert child.exitcode == 0
    finally:
        if child.is_alive():
            child.kill()
        child.join()
        child.close()
