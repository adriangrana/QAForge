"""Real loopback TLS and HTTP framing tests. Never contacts a public address.

The socket test adapter maps the one validated numeric destination to a local
fixture port. Production validation and TLS hostname checks remain intact.
OpenSSL CLI is a test-only prerequisite; keys are generated in pytest tmp_path.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID
import socket
import ssl
import subprocess

import pytest
from qaforge import target_transport as transport
from qaforge.target_authorization import ReadApproval, ReadPolicy
from qaforge.target_gateway import ReadAdmission
from qaforge.target_scope import ProposedReadScope


@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    root = tmp_path_factory.mktemp("loopback-tls")
    cert, key = root / "cert.pem", root / "key.pem"
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(key), "-out", str(cert), "-days", "1",
        "-subj", "/CN=example.com", "-addext", "subjectAltName=DNS:example.com",
    ], check=True, capture_output=True, timeout=15)
    return cert, key


@pytest.mark.parametrize("hostname,trust,response,expected", [
    ("example.com", True, b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok", "ok"),
    ("example.com", True, b"HTTP/1.1 302 Found\r\nLocation: https://other.example.com/\r\nContent-Length: 0\r\n\r\n", "Response status not supported"),
    ("example.com", True, b"HTTP/1.1 200 OK\r\nContent-Length: 262145\r\n\r\n", "Response body limit exceeded"),
    ("example.com", True, b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\nok", "Incomplete response body"),
    ("other.example.com", True, b"", "HTTPS transport failed"),
    ("example.com", False, b"", "HTTPS transport failed"),
])
def test_real_tls_and_http(monkeypatch, certificate, hostname, trust, response, expected):
    cert, key = certificate
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert, key)
    client_context = ssl.create_default_context(cafile=str(cert)) if trust else ssl.create_default_context()
    assert client_context.check_hostname and client_context.verify_mode == ssl.CERT_REQUIRED
    now = datetime.now(timezone.utc)
    origin = "https://" + hostname
    policy = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope(origin, ("/catalog",)), 1)
    approval = ReadApproval(UUID(int=3), policy, now, now + timedelta(minutes=1))
    resolutions, dials, observed = [], [], []
    sni = []
    server_context.set_servername_callback(lambda sock, name, ctx: sni.append(name))
    def resolve(host):
        resolutions.append(host)
        return ("1.1.1.1",)
    session = ReadAdmission(policy, approval, clock=lambda: now, revoked=lambda: False, resolve=resolve)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(4)
        local = listener.getsockname()

        class LoopbackSocket(socket.socket):
            def connect(self, address):
                dials.append(address)
                assert address == ("1.1.1.1", 443)
                return super().connect(local)

        def serve():
            raw, _ = listener.accept()
            with raw:
                raw.settimeout(4)
                try:
                    tls = server_context.wrap_socket(raw, server_side=True)
                except ssl.SSLError:
                    return
                with tls:
                    data = bytearray()
                    while b"\r\n\r\n" not in data and len(data) < 8192:
                        part = tls.recv(1024)
                        if not part:
                            break
                        data.extend(part)
                    observed.append(bytes(data))
                    if response:
                        tls.sendall(response)

        # Replace only the transport's socket module reference; the local
        # server and Python SSL implementation use real sockets normally.
        monkeypatch.setattr(transport, "socket", SimpleNamespace(
            socket=LoopbackSocket, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM))
        monkeypatch.setattr(transport.ssl, "create_default_context", lambda: client_context)
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(serve)
            if expected == "ok":
                assert transport.read(session, origin + "/catalog") == transport.ReadResponse(200, b"ok")
            else:
                with pytest.raises(transport.TransportDenied, match="^" + expected + "$"):
                    transport.read(session, origin + "/catalog")
            task.result(timeout=6)
        assert resolutions == [hostname]
        assert dials == [("1.1.1.1", 443)]
        assert sni == [hostname]
        assert session.attempts == 1
        if expected == "HTTPS transport failed":
            assert observed == []  # no HTTP request before verified TLS
        else:
            assert len(observed) == 1
            assert observed[0].startswith(b"GET /catalog HTTP/1.1\r\n")
            assert b"Host: example.com\r\n" in observed[0]
            assert b"Cookie:" not in observed[0] and b"Authorization:" not in observed[0]
