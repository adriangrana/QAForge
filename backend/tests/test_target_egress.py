import socket
from uuid import UUID

import pytest
from qaforge.target_authorization import ReadPolicy
from qaforge.target_egress import EgressBinding, EgressDenied
from qaforge.target_scope import ProposedReadScope

POLICY = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope("https://example.com", ("/", "/catalog")), 2)
BINDING = EgressBinding(UUID(int=3), POLICY, ("8.8.8.8", "1.1.1.1"))


def record(address, port=443):
    return (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, port))


def test_exact_absolute_ipv4_lookup(monkeypatch):
    calls = []
    def lookup(*args):
        calls.append(args)
        return [record("8.8.8.8"), record("1.1.1.1"), record("8.8.8.8")]
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    assert BINDING.resolve("example.com") == ("1.1.1.1", "8.8.8.8")
    assert calls == [("example.com.", 443, socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)]


@pytest.mark.parametrize("host", ["other.example.com", "example.com.", "EXAMPLE.COM", "127.0.0.1", None])
def test_wrong_host_never_resolves(monkeypatch, host):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("unexpected lookup"))
    with pytest.raises(EgressDenied, match="Hostname outside egress binding"):
        BINDING.resolve(host)


@pytest.mark.parametrize("records", [[], [record("1.1.1.1")]*17, [record("127.0.0.1")],
    [record("1.1.1.1"), record("10.0.0.1")], [record("1.1.1.1"), record("9.9.9.9")],
    [record("1.1.1.1", 80)], [(socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("::1", 443, 0, 0))],
    [record("1.1.1.1")[:-1]], [record("008.8.8.8")]])
def test_all_answers_must_be_approved(monkeypatch, records):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: records)
    with pytest.raises(EgressDenied, match="^Destination resolution denied$"):
        BINDING.resolve("example.com")


def test_resolution_error_sanitized(monkeypatch):
    def fail(*args):
        raise socket.gaierror("private-canary")
    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(EgressDenied, match="^Destination resolution denied$"):
        BINDING.resolve("example.com")


def test_digest_binds_target_policy_and_addresses():
    assert BINDING.digest == EgressBinding(UUID(int=3), POLICY, ("1.1.1.1", "8.8.8.8", "1.1.1.1")).digest
    assert BINDING.digest != EgressBinding(UUID(int=4), POLICY, BINDING.addresses).digest
    assert BINDING.digest != EgressBinding(UUID(int=3), POLICY, ("1.1.1.1",)).digest
    assert BINDING.digest != EgressBinding(UUID(int=3), ReadPolicy(POLICY.project_id, POLICY.environment_id, POLICY.scope, 1), BINDING.addresses).digest


@pytest.mark.parametrize("addresses", [(), ("127.0.0.1",), ("1.1.1.1", "169.254.169.254"), ["1.1.1.1"]])
def test_invalid_operator_addresses(addresses):
    with pytest.raises(ValueError):
        EgressBinding(UUID(int=3), POLICY, addresses)


@pytest.mark.parametrize("args", [("example.com", "9.9.9.9", "/", 443, "GET"),
    ("other.example.com", "1.1.1.1", "/", 443, "GET"), ("example.com", "1.1.1.1", "/outside", 443, "GET"),
    ("example.com", "1.1.1.1", "/", 80, "GET"), ("example.com", "1.1.1.1", "/", 443, "POST")])
def test_independent_dial_check(args):
    assert not BINDING.permits_dial(*args)


def test_approved_dial():
    assert BINDING.permits_dial("example.com", "1.1.1.1", "/catalog", 443, "GET")
