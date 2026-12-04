import http.client
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import pytest

from qaforge import http_fixture
from qaforge.http_fixture import ORIGIN, TRAP, allowed, fixture


def request(proxy, url, method="GET", host="qaforge-demo.invalid"):
    endpoint = urlsplit(proxy)
    conn = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=3)
    try:
        conn.request(method, url, headers={"Host": host})
        response = conn.getresponse()
        return response.status, response.read().decode()
    finally:
        conn.close()


@pytest.mark.parametrize("defective", [True, False])
def test_fixture_contract(defective):
    with fixture(defective=defective) as (proxy, audit):
        assert request(proxy, ORIGIN + "/")[0] == 200
        code, body = request(proxy, ORIGIN + "/status")
        assert code == 200
        assert ("throw new Error" in body) == defective
        assert request(proxy, ORIGIN + "/broken")[0] == (404 if defective else 200)
        assert audit["accepted"] == 3


@pytest.mark.parametrize("url,method,host", [
    (TRAP, "GET", "qaforge-trap.invalid"),
    (ORIGIN + "/", "POST", "qaforge-demo.invalid"),
    ("qaforge-demo.invalid:443", "CONNECT", "qaforge-demo.invalid"),
    (ORIGIN + "/?q=1", "GET", "qaforge-demo.invalid"),
    (ORIGIN + "/", "GET", "other.invalid"),
    ("http://127.0.0.1/", "GET", "127.0.0.1"),
    ("/", "GET", "qaforge-demo.invalid"),
])
def test_transport_denies(url, method, host):
    with fixture(defective=True) as (proxy, audit):
        assert request(proxy, url, method, host)[0] == 403
        assert audit == {"accepted": 0, "denied": 1, "budget_denied": 0}


def test_request_limit():
    with fixture(defective=False, max_requests=2) as (proxy, audit):
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert request(proxy, TRAP)[0] == 403
        assert request(proxy, ORIGIN + "/")[0] == 429
        assert audit == {"accepted": 1, "denied": 1, "budget_denied": 1}


def test_exact_scope():
    assert allowed(ORIGIN + "/catalog")
    assert not allowed(ORIGIN + "/catalog#x")
    assert not allowed(ORIGIN + "/catalog?x=1")
    assert not allowed(TRAP)


def test_rate_limit_and_refill_over_real_http(monkeypatch):
    # Deterministic clock avoids making the assertion depend on host speed.
    now = [100.0]
    monkeypatch.setattr(http_fixture, "monotonic", lambda: now[0])
    monkeypatch.setattr(http_fixture, "RATE_PER_SECOND", 4)
    monkeypatch.setattr(http_fixture, "RATE_BURST", 3)
    with fixture(defective=False, max_requests=6) as (proxy, audit):
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert request(proxy, TRAP)[0] == 403
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert request(proxy, ORIGIN + "/")[0] == 429
        now[0] += 0.125
        assert request(proxy, ORIGIN + "/")[0] == 429
        now[0] += 0.125
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert request(proxy, ORIGIN + "/")[0] == 429
        now[0] += 10
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert request(proxy, ORIGIN + "/")[0] == 429
        assert audit == {"accepted": 5, "denied": 1, "budget_denied": 1, "rate_denied": 3}


def test_parallel_requests_cannot_overrun_total_budget():
    with fixture(defective=False, max_requests=5) as (proxy, audit):
        with ThreadPoolExecutor(max_workers=4) as pool:
            codes = list(pool.map(lambda _: request(proxy, ORIGIN + "/")[0], range(12)))
        assert sorted(codes) == [200] * 5 + [429] * 7
        assert audit == {"accepted": 5, "denied": 0, "budget_denied": 7}


def test_connection_slots_bound_and_recover(monkeypatch):
    monkeypatch.setattr(http_fixture, "MAX_CONNECTIONS", 2)
    both = threading.Event()
    empty = threading.Event()
    cls = http_fixture.BoundedFixtureServer
    original_process = cls.process_request
    original_release = cls.release_client

    def observe_admission(self, client, address):
        original_process(self, client, address)
        with self.clients_lock:
            if len(self.clients) == 2:
                both.set()

    def observe_release(self, client):
        original_release(self, client)
        with self.clients_lock:
            if not self.clients:
                empty.set()

    monkeypatch.setattr(cls, "process_request", observe_admission)
    monkeypatch.setattr(cls, "release_client", observe_release)
    # Test-only longer idle timeout prevents expiry from racing this control.
    monkeypatch.setattr(http_fixture, "IDLE_SECONDS", 5)
    with fixture(defective=False) as (proxy, audit):
        endpoint = ("127.0.0.1", urlsplit(proxy).port)
        clients = []
        try:
            for _ in range(2):
                sock = socket.create_connection(endpoint, timeout=2)
                clients.append(sock)
                sock.sendall(b"GET http://qaforge-demo.invalid/ HTTP/1.1\r\n")
            assert both.wait(2)
            with socket.create_connection(endpoint, timeout=2) as excess:
                try:
                    assert excess.recv(1) == b""
                except ConnectionResetError:
                    pass
            assert audit["connection_denied"] == 1
            assert audit["accepted"] == 0
        finally:
            for sock in clients:
                sock.close()
        assert empty.wait(2)
        assert request(proxy, ORIGIN + "/")[0] == 200
        assert audit["accepted"] == 1


def test_reject_ambiguous_headers_and_unknown_method():
    with fixture(defective=False) as (proxy, audit):
        endpoint = urlsplit(proxy)
        conn = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=3)
        try:
            conn.putrequest("GET", ORIGIN + "/", skip_host=True)
            conn.putheader("Host", "qaforge-demo.invalid")
            conn.putheader("Host", "other.invalid")
            conn.endheaders()
            response = conn.getresponse()
            assert response.status == 403
            response.read()
        finally:
            conn.close()
        conn = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=3)
        try:
            conn.request("GET", ORIGIN + "/", body=b"x", headers={"Host": "qaforge-demo.invalid"})
            response = conn.getresponse()
            assert response.status == 403
            response.read()
        finally:
            conn.close()
        code, body = request(proxy, ORIGIN + "/", method="QAFORGE_TEST_CANARY")
        assert code == 501 and "QAFORGE_TEST_CANARY" not in body
        assert audit == {"accepted": 0, "denied": 3, "budget_denied": 0}
