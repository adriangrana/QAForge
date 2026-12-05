"""Native NSS test. Requires the disposable network-none container and fixed hosts entries."""
import socket
from uuid import UUID

import pytest
from qaforge.target_authorization import ReadPolicy
from qaforge.target_egress import EgressBinding, EgressDenied
from qaforge.target_scope import ProposedReadScope


def binding(host):
    return EgressBinding(UUID(int=3),
                         ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope("https://"+host, ("/",)), 1),
                         ("1.1.1.1",))


def test_native_resolver_on_disposable_hosts():
    assert {name for _, name in socket.if_nameindex()} == {"lo"}
    # These synthetic name-service records come from Docker --add-host, not DNS.
    assert binding("resolver.example.com").resolve("resolver.example.com") == ("1.1.1.1",)
    with pytest.raises(EgressDenied, match="Destination resolution denied"):
        binding("resolver-denied.example.com").resolve("resolver-denied.example.com")
