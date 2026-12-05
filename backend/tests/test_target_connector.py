from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from ipaddress import IPv4Address
import multiprocessing
import socket
import time
from uuid import UUID

import pytest
from qaforge.target_bridge import Document
from qaforge.target_connector import Connector, ConnectorDenied, ConnectorPlan, _HEADER, _RESULT, request_pinned
from qaforge.target_scope import ProposedReadScope

PLAN = ConnectorPlan(UUID(int=1), "a"*64, ProposedReadScope("https://example.com", ("/", "/catalog")), ("1.1.1.1",), 3)


def frame(ordinal=1, address="1.1.1.1", path=b"/", digest=PLAN.digest, size=None):
    return _HEADER.pack(digest, ordinal, IPv4Address(address).packed, len(path) if size is None else size) + path


def exchange(connector, data):
    left, right = socket.socketpair()
    with left, ThreadPoolExecutor(max_workers=1) as pool:
        def serve():
            with right:
                connector.serve(right)
        future = pool.submit(serve)
        left.settimeout(2)
        left.sendall(data)
        left.shutdown(socket.SHUT_WR)
        output = bytearray()
        try:
            while part := left.recv(65536):
                output.extend(part)
        except ConnectionResetError:
            # Closing a socket with an unread invalid frame can reset the peer.
            pass
        future.result(timeout=3)
    return bytes(output)


def setup():
    calls = []
    def fetch(*args):
        calls.append(args)
        return Document(200, b"ok")
    return Connector(PLAN, deadline=time.monotonic()+10, fetch=fetch), calls


def test_ordered_attempts_and_gap():
    connector, calls = setup()
    assert exchange(connector, frame()) == _RESULT.pack(200, 2)+b"ok"
    assert exchange(connector, frame(3, path=b"/catalog")) == _RESULT.pack(200, 2)+b"ok"
    for ordinal in (1, 2, 3, 4):
        assert exchange(connector, frame(ordinal)) == _RESULT.pack(0, 0)
    assert calls == [("example.com", "1.1.1.1", "/"), ("example.com", "1.1.1.1", "/catalog")]


@pytest.mark.parametrize("data", [b"", frame()[:-1], frame()+b"x", frame(0), frame(4),
    frame(address="127.0.0.1"), frame(address="8.8.8.8"), frame(path=b"/outside"),
    frame(path=b"/catalog?x=1"), frame(path=b"\xff"), frame(path=b"", size=0),
    frame(size=513), frame(digest=b"x"*32)])
def test_malformed_or_wrong_scope_never_dials(data):
    connector, calls = setup()
    assert exchange(connector, data) in (b"", _RESULT.pack(0, 0))
    assert calls == []


def test_failed_transport_spends_ordinal():
    calls = []
    def fetch(*args):
        calls.append(args)
        raise RuntimeError("private-canary")
    connector = Connector(PLAN, deadline=time.monotonic()+10, fetch=fetch)
    for _ in range(2):
        assert exchange(connector, frame()) == _RESULT.pack(0, 0)
    assert len(calls) == 1


@pytest.mark.parametrize("patch", [{"session_id":UUID(int=0)}, {"egress_sha256":"x"*64},
    {"addresses":("10.0.0.1",)}, {"max_requests":True}, {"max_requests":101}])
def test_invalid_plan(patch):
    with pytest.raises((ConnectorDenied, ValueError)):
        replace(PLAN, **patch)


def test_digest_changes_with_session_budget_scope_and_addresses():
    for patch in ({"session_id":UUID(int=2)}, {"max_requests":2}, {"egress_sha256":"b"*64},
                  {"scope":ProposedReadScope(PLAN.scope.origin,("/",))}, {"addresses":("8.8.8.8",)}):
        assert replace(PLAN, **patch).digest != PLAN.digest


def _serve(path, ready):
    connector = Connector(PLAN, deadline=time.monotonic()+10, fetch=lambda *a:Document(404,b"fixture"))
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(path)
        listener.listen(1)
        listener.settimeout(5)
        ready.set()
        for _ in range(2):
            peer, _ = listener.accept()
            with peer:
                connector.serve(peer)


def test_private_connector_separate_process(tmp_path):
    path = str(tmp_path/"connector.sock")
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    child = ctx.Process(target=_serve, args=(path,ready))
    child.start()
    try:
        assert ready.wait(4)
        assert request_pinned(path,PLAN,1,"1.1.1.1","/",deadline=time.monotonic()+3) == Document(404,b"fixture")
        with pytest.raises(ConnectorDenied):
            request_pinned(path,PLAN,1,"1.1.1.1","/",deadline=time.monotonic()+3)
        child.join(4)
        assert child.exitcode == 0
    finally:
        if child.is_alive():
            child.kill()
        child.join()
        child.close()


def test_client_denies_invalid_before_connect(tmp_path):
    with pytest.raises(ConnectorDenied,match="outside plan"):
        request_pinned(str(tmp_path/"absent"),PLAN,1,"8.8.8.8","/",deadline=time.monotonic()+3)
