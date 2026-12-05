"""Control-plane composition with a real private socket, synthetic DNS and ledger."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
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
