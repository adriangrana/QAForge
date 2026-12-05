"""Composed egress binding, durable admission and static transport controls."""
from dataclasses import replace
import socket
from uuid import UUID

import pytest
from qaforge import target_static_gateway as gateway
from qaforge.target_authorization import ReadPolicy
from qaforge.target_bridge import Document
from qaforge.target_egress import EgressBinding, EgressDenied
from qaforge.target_gateway import AdmissionDenied, PinnedRequest
from qaforge.target_scope import ProposedReadScope
from qaforge.target_session import SessionIntent
from qaforge.target_transport import ReadResponse

POLICY = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope("https://example.com", ("/", "/catalog")), 2)
BINDING = EgressBinding(UUID(int=3), POLICY, ("1.1.1.1",))
INTENT = SessionIntent(UUID(int=4), POLICY.project_id, POLICY.environment_id, BINDING.target_id, POLICY.digest, 2, 10)
URL = "https://example.com/catalog"


def record(address):
    return (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, 443))


def run(**kwargs):
    return gateway.read_bound_static(INTENT, URL, binding=BINDING, expected_egress_sha256=BINDING.digest, **kwargs)


def test_composed_binding(monkeypatch):
    events = []
    def lookup(*args):
        events.append("resolve")
        return [record("1.1.1.1")]
    def reserve(*args):
        assert args == (INTENT, URL, "GET")
        events.append("reserve")
        return 2
    def still_valid(*args):
        assert args == (INTENT, 2, URL, "GET")
        events.append("check")
        return True
    def dial(request, *, require_html):
        assert request == PinnedRequest("example.com", "1.1.1.1", "/catalog") and require_html
        events.append("dial")
        return ReadResponse(200,b"<h1>fixture</h1>")
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(gateway, "_read_pinned", dial)
    assert run(reserve=reserve, still_valid=still_valid) == Document(200,b"<h1>fixture</h1>")
    assert events == ["reserve", "resolve", "check", "dial", "check"]


@pytest.mark.parametrize("patch", [{"project_id": UUID(int=5)}, {"environment_id": UUID(int=6)},
                                   {"target_id": UUID(int=7)}, {"policy_sha256": "a"*64},
                                   {"max_requests":3}])
def test_session_mismatch_denies_before_reservation(monkeypatch, patch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("unexpected resolution"))
    with pytest.raises(EgressDenied):
        gateway.read_bound_static(replace(INTENT, **patch), URL, binding=BINDING,
                                  expected_egress_sha256=BINDING.digest,
                                  reserve=lambda *a: pytest.fail("unexpected reservation"),
                                  still_valid=lambda *a: pytest.fail("unexpected check"))


def test_changed_binding_digest_denied(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("unexpected resolution"))
    changed = EgressBinding(BINDING.target_id, POLICY, ("8.8.8.8",))
    with pytest.raises(EgressDenied):
        gateway.read_bound_static(INTENT, URL, binding=changed, expected_egress_sha256=BINDING.digest,
                                  reserve=lambda *a: pytest.fail("unexpected reservation"),
                                  still_valid=lambda *a: pytest.fail("unexpected check"))


def test_wrong_route_before_reservation(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("unexpected resolution"))
    with pytest.raises(EgressDenied):
        gateway.read_bound_static(INTENT, POLICY.scope.origin+"/outside", binding=BINDING,
                                  expected_egress_sha256=BINDING.digest,
                                  reserve=lambda *a: pytest.fail("unexpected reservation"),
                                  still_valid=lambda *a: pytest.fail("unexpected check"))


def test_resolved_unapproved_address_consumes_attempt(monkeypatch):
    used = []
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: [record("8.8.8.8")])
    monkeypatch.setattr(gateway, "_read_pinned", lambda *a, **k: pytest.fail("unexpected dial"))
    def reserve(*args):
        used.append(args)
        return 1
    with pytest.raises(AdmissionDenied):
        run(reserve=reserve, still_valid=lambda *a: pytest.fail("unexpected check"))
    assert used == [(INTENT, URL, "GET")]


def test_transport_rechecks_binding_even_if_resolver_compromised(monkeypatch):
    monkeypatch.setattr(EgressBinding, "resolve", lambda *a: ("8.8.8.8",))
    monkeypatch.setattr(gateway, "_read_pinned", lambda *a, **k: pytest.fail("unexpected dial"))
    with pytest.raises(AdmissionDenied):
        run(reserve=lambda *a: 1, still_valid=lambda *a: True)
