from datetime import datetime, timedelta, timezone
from email.message import Message
from unittest.mock import Mock
from uuid import UUID
import socket
import ssl

import pytest
from qaforge.target_authorization import ReadApproval, ReadPolicy
from qaforge.target_gateway import AdmissionDenied, PinnedRequest, ReadAdmission
from qaforge.target_scope import ProposedReadScope
from qaforge import target_transport as transport

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
ORIGIN = "https://example.com"
URL = ORIGIN + "/catalog"
POLICY = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope(ORIGIN, ("/catalog",)), 2)
APPROVAL = ReadApproval(UUID(int=3), POLICY, NOW, NOW + timedelta(hours=1))


def admission(approval=APPROVAL):
    return ReadAdmission(POLICY, approval, clock=lambda: NOW, revoked=lambda: False,
                         resolve=lambda _: ("8.8.8.8", "1.1.1.1"))


def fake_response(monkeypatch, headers, status=200, body=b"ok"):
    response = Mock(status=status, headers=Message())
    for key, value in headers:
        response.headers[key] = value
    response.read.return_value = body
    connection = Mock()
    connection.getresponse.return_value = response
    factory = Mock(return_value=connection)
    monkeypatch.setattr(transport, "_PinnedHTTPSConnection", factory)
    return factory, connection, response


def test_exact_request_and_bounded_body(monkeypatch):
    factory, connection, response = fake_response(monkeypatch, [("Content-Length", "2")])
    session = admission()
    assert transport.read(session, URL) == transport.ReadResponse(200, b"ok")
    factory.assert_called_once_with(PinnedRequest("example.com", "1.1.1.1", "/catalog"))
    connection.request.assert_called_once_with("GET", "/catalog", headers={
        "Host": "example.com", "Accept-Encoding": "identity", "Connection": "close",
        "User-Agent": "QAForge-ReadPrototype/1"})
    response.read.assert_called_once_with(2)
    connection.close.assert_called_once()
    assert session.attempts == 1


@pytest.mark.parametrize("status,headers", [
    (302, [("Location", "https://other.example.com/"), ("Content-Length", "2")]),
    (304, [("Content-Length", "0")]), (200, []),
    (200, [("Content-Length", "2"), ("Content-Length", "2")]),
    (200, [("Content-Length", "2"), ("Transfer-Encoding", "chunked")]),
    (200, [("Content-Length", "2"), ("Content-Encoding", "gzip")]),
    (200, [("Content-Length", "262145")]), (200, [("Content-Length", "-2")]),
    (200, [("Content-Length", "999999999999999999")]),
])
def test_unsupported_response_never_read_or_followed(monkeypatch, status, headers):
    factory, connection, response = fake_response(monkeypatch, headers, status=status)
    session = admission()
    with pytest.raises(transport.TransportDenied):
        transport.read(session, URL)
    factory.assert_called_once()
    response.read.assert_not_called()
    connection.close.assert_called_once()
    assert session.attempts == 1


def test_incomplete_response(monkeypatch):
    _, connection, _ = fake_response(monkeypatch, [("Content-Length", "4")])
    with pytest.raises(transport.TransportDenied, match="Incomplete response body"):
        transport.read(admission(), URL)
    connection.close.assert_called_once()


def test_no_connection_without_approval(monkeypatch):
    factory, _, _ = fake_response(monkeypatch, [])
    with pytest.raises(AdmissionDenied):
        transport.read(admission(None), URL)
    factory.assert_not_called()


def test_tls_error_is_sanitized_and_not_retried(monkeypatch):
    factory, connection, _ = fake_response(monkeypatch, [])
    connection.request.side_effect = ssl.SSLError("private-canary")
    with pytest.raises(transport.TransportDenied, match="^HTTPS transport failed$"):
        transport.read(admission(), URL)
    factory.assert_called_once()
    connection.request.assert_called_once()
    connection.close.assert_called_once()


def test_numeric_dial_and_tls_identity_without_network(monkeypatch):
    connection = transport._PinnedHTTPSConnection(PinnedRequest("example.com", "1.1.1.1", "/catalog"))
    assert connection._context.check_hostname
    assert connection._context.verify_mode == ssl.CERT_REQUIRED
    raw, tls = Mock(), Mock()
    factory = Mock(return_value=raw)
    monkeypatch.setattr(transport.socket, "socket", factory)
    monkeypatch.setattr(connection._context, "wrap_socket", Mock(return_value=tls))
    connection.connect()
    factory.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
    raw.connect.assert_called_once_with(("1.1.1.1", 443))
    connection._context.wrap_socket.assert_called_once_with(raw, server_hostname="example.com")
    assert connection.sock is tls
    connection.close()


def test_tls_failure_closes_raw_socket(monkeypatch):
    connection = transport._PinnedHTTPSConnection(PinnedRequest("example.com", "1.1.1.1", "/catalog"))
    raw = Mock()
    monkeypatch.setattr(transport.socket, "socket", Mock(return_value=raw))
    monkeypatch.setattr(connection._context, "wrap_socket", Mock(side_effect=ssl.SSLError("bad cert")))
    with pytest.raises(ssl.SSLError):
        connection.connect()
    raw.close.assert_called_once()


def test_transport_rejects_private_ip_before_socket(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(transport.socket, "socket", factory)
    with pytest.raises(ValueError):
        transport._PinnedHTTPSConnection(PinnedRequest("example.com", "127.0.0.1", "/catalog"))
    factory.assert_not_called()
