import http.client
from urllib.parse import urlsplit

import pytest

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
