"""Disposable integration fixture, never a live-target broker entrypoint.

The TLS server is real, but the test-only dial maps the approved numeric intent
onto a loopback listener. No public hostname is resolved or contacted.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID
import os
import socket
import ssl
import sys
import time

from qaforge import target_transport as transport
from qaforge.target_bridge import serve_connection
from qaforge.target_deadline import Outcome
from qaforge.target_scope import ProposedReadScope
from qaforge.target_session import SessionDenied, SessionIntent
from qaforge.target_static_gateway import read_static, supervise_session

ORIGIN = "https://example.com"
SCOPE = ProposedReadScope(ORIGIN, ("/", "/catalog"))
IPC_PATH = "/ipc/bridge.sock"
HOME = b'<h1>Home</h1><a href="/catalog">Catalog</a><a href="https://example.com/catalog">Duplicate</a><a href="/outside">Outside</a><a href="https://other.example.com/">Other</a><a href="/catalog?x=1">Query</a><a href="/a/../catalog">Normalized</a><script>document.body.innerText="BAD"</script><img src="https://other.example.com/secret">'
CATALOG = b'<h1>Missing catalog</h1><a href="/outside">Outside</a>'


def serve_fixture(intent, ipc_path, cert_path, key_path, reserve, still_valid):
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert_path, key_path)
    client_context = ssl.create_default_context(cafile=str(cert_path))
    assert client_context.check_hostname and client_context.verify_mode == ssl.CERT_REQUIRED
    sni, observed, resolutions, dials = [], [], [], []
    server_context.set_servername_callback(lambda sock, name, ctx: sni.append(name))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener, \
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as ipc:
        listener.bind(("127.0.0.1", 0))
        listener.listen(2)
        listener.settimeout(12)
        address = listener.getsockname()

        class FixtureSocket(socket.socket):
            def connect(self, destination):
                assert destination == ("1.1.1.1", 443)
                dials.append(destination)
                return super().connect(address)

        def serve_tls():
            for path, status, body in (("/", b"200 OK", HOME), ("/catalog", b"404 Not Found", CATALOG)):
                raw, _ = listener.accept()
                with raw:
                    raw.settimeout(4)
                    with server_context.wrap_socket(raw, server_side=True) as tls:
                        request = bytearray()
                        while b"\r\n\r\n" not in request and len(request) < 8192:
                            part = tls.recv(1024)
                            if not part:
                                break
                            request.extend(part)
                        assert bytes(request).startswith(f"GET {path} HTTP/1.1\r\n".encode("ascii"))
                        assert b"Host: example.com\r\n" in request
                        assert b"Cookie:" not in request and b"Authorization:" not in request
                        observed.append(path)
                        tls.sendall(b"HTTP/1.1 " + status + b"\r\nContent-Type: text/html; charset=utf-8\r\n"
                                    + b"Content-Length: " + str(len(body)).encode("ascii")
                                    + b"\r\nConnection: close\r\nSet-Cookie: fixture=canary\r\nX-Fixture-Private: canary\r\n\r\n" + body)

        def resolve(hostname):
            assert hostname == "example.com"
            resolutions.append(hostname)
            return ("1.1.1.1",)

        def fetch(url):
            return read_static(intent, url, reserve=reserve, still_valid=still_valid, resolve=resolve)

        original_socket, original_context = transport.socket, transport.ssl.create_default_context
        transport.socket = SimpleNamespace(socket=FixtureSocket, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM)
        transport.ssl.create_default_context = lambda: client_context
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                upstream = pool.submit(serve_tls)
                ipc.bind(str(ipc_path))
                os.chmod(ipc_path, 0o600)
                ipc.listen(2)
                # Outside scope, two authorized documents, then exhausted budget.
                for _ in range(4):
                    ipc.settimeout(12)
                    connection, _ = ipc.accept()
                    with connection:
                        serve_connection(connection, fetch, scope=SCOPE, deadline=time.monotonic()+5)
                upstream.result(timeout=5)
        finally:
            transport.socket = original_socket
            transport.ssl.create_default_context = original_context
    assert observed == ["/", "/catalog"]
    assert resolutions == sni == ["example.com", "example.com"]
    assert dials == [("1.1.1.1", 443)] * 2


def _database_fixture(intent):
    from qaforge import m2_target_sessions as sessions
    serve_fixture(intent, IPC_PATH, Path("/cert/cert.pem"), Path("/cert/key.pem"),
                  sessions.reserve, sessions.still_valid)


def main():
    from qaforge import m2_target_sessions as sessions
    from qaforge.project_policy import DEFAULT_PROJECT
    project, environment, target, session = map(UUID, sys.argv[1:5])
    assert project == environment and project != DEFAULT_PROJECT
    assert os.environ["QAFORGE_DB_NAME"] == "qaforge"
    intent = SessionIntent(session, project, environment, target, sys.argv[5], 2, 35)
    result = supervise_session(intent, _database_fixture, (intent,),
                               open_fresh=sessions.open_fresh_session, close=sessions.close)
    assert result is Outcome.COMPLETED, result.value
    row = sessions.open_session(intent)
    assert row["requests_used"] == 2 and row["close_reason"] == "completed" and row["closed_at"] is not None
    try:
        sessions.open_fresh_session(intent)
    except SessionDenied:
        pass
    else:
        raise AssertionError("Closed session can be relaunched")
    print("Pipeline fixture: exactly two verified TLS documents, durable budget exhausted, session closed", flush=True)


if __name__ == "__main__":
    main()
