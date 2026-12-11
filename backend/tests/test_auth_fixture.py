"""Real HTTP controls for the fixed, non-forwarding authentication fixture."""
from http.client import HTTPConnection
from urllib.parse import urlsplit

import pytest

from qaforge.auth_fixture import ACCOUNT, HOST, LOGIN, MARK, MARK_BODY, SESSION, auth_fixture
from qaforge.http_fixture import fixture


def send(proxy, method, url, body=None, cookie=None, **extra):
    headers = {"Host": HOST}
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if cookie is not None:
        headers["Cookie"] = cookie
    headers.update(extra)
    conn = HTTPConnection("127.0.0.1", urlsplit(proxy).port, timeout=3)
    try:
        conn.request(method, url, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read(), response.getheader("Set-Cookie")
    finally:
        conn.close()


def login(proxy, state):
    status, _, header = send(proxy, "POST", SESSION, state.login_body())
    if status != 200 or not header or "; HttpOnly; SameSite=Strict" not in header:
        raise AssertionError("Fixture login did not produce the expected cookie")
    return header.split(";", 1)[0]


def test_authentication_and_reset():
    with auth_fixture() as (proxy, state, audit):
        assert send(proxy, "GET", ACCOUNT)[0] == 401
        cookie = login(proxy, state)
        status, body, _ = send(proxy, "GET", ACCOUNT, cookie=cookie)
        assert status == 200 and b">initial<" in body
        assert send(proxy, "POST", MARK, MARK_BODY, cookie)[0] == 200
        assert send(proxy, "POST", MARK, MARK_BODY, cookie)[0] == 409
        assert b">checked<" in send(proxy, "GET", ACCOUNT, cookie=cookie)[1]
        state.reset()
        assert send(proxy, "GET", ACCOUNT, cookie=cookie)[0] == 401
        assert send(proxy, "POST", MARK, MARK_BODY, cookie)[0] == 401
        fresh = login(proxy, state)
        assert b">initial<" in send(proxy, "GET", ACCOUNT, cookie=fresh)[1]
        assert audit["accepted"] == 10
        with pytest.raises(ValueError):
            state.reset()


def test_single_attempt_and_no_external_routes():
    with auth_fixture() as (proxy, state, audit):
        assert send(proxy, "POST", SESSION, b"username=wrong&password=wrong")[0] == 401
        assert send(proxy, "POST", SESSION, state.login_body())[0] == 403
        assert send(proxy, "GET", "http://qaforge-trap.invalid/forbidden")[0] == 403
        assert send(proxy, "POST", ACCOUNT, MARK_BODY)[0] == 403
        assert send(proxy, "POST", LOGIN, MARK_BODY)[0] == 403
        assert send(proxy, "POST", MARK, MARK_BODY, "qaforge_session=invalid")[0] == 401
        assert send(proxy, "POST", SESSION, b"x"*257)[0] == 403
        assert send(proxy, "GET", ACCOUNT, Authorization="Bearer invalid")[0] == 403
        assert audit["denied"] == 6


def test_auth_is_not_enabled_on_original_fixture():
    with fixture(defective=False) as (proxy, audit):
        assert send(proxy, "GET", LOGIN)[0] == 403
        assert send(proxy, "POST", SESSION, b"username=wrong&password=wrong")[0] == 403
        assert audit["denied"] == 2


def test_fixture_total_request_budget():
    with auth_fixture() as (proxy, _, audit):
        for _ in range(12):
            assert send(proxy, "GET", ACCOUNT)[0] == 401
        assert send(proxy, "GET", ACCOUNT)[0] == 429
        assert audit["accepted"] == 12 and audit["budget_denied"] == 1

def test_scoped_reader_cannot_mutate():
    with auth_fixture(profile="reader") as (proxy, state, audit):
        cookie = login(proxy, state)
        status, body, _ = send(proxy, "GET", ACCOUNT, cookie=cookie)
        assert status == 200 and b">initial<" in body and b'id="mark"' not in body
        assert send(proxy, "POST", MARK, MARK_BODY, cookie)[0] == 403
        assert b">initial<" in send(proxy, "GET", ACCOUNT, cookie=cookie)[1]
        assert audit["denied"] == 1


def test_scoped_editor_and_independent_session():
    with auth_fixture(profile="editor") as (proxy, state, _):
        cookie = login(proxy, state)
        assert send(proxy, "POST", MARK, MARK_BODY, cookie)[0] == 200
        with auth_fixture(profile="editor") as (other, other_state, _):
            assert send(other, "GET", ACCOUNT, cookie=cookie)[0] == 401
            fresh = login(other, other_state)
            assert b">initial<" in send(other, "GET", ACCOUNT, cookie=fresh)[1]
        assert b">checked<" in send(proxy, "GET", ACCOUNT, cookie=cookie)[1]
