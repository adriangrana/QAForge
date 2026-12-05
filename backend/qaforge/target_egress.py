"""Trusted, inactive IPv4 resolver and explicit destination binding.

The operator/control plane supplies a reviewed address set independently of
DNS. Never construct this binding from a browser request or automatic DNS
answers. This is application-level admission, not an OS firewall. Invoke DNS
only in a supervised trusted broker with an independently restricted network.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import socket
from uuid import UUID

from .target_authorization import ReadPolicy
from .target_scope import validate_ipv4_answers


class EgressDenied(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class EgressBinding:
    target_id: UUID
    policy: ReadPolicy
    addresses: tuple[str, ...]

    def __post_init__(self):
        if (type(self.target_id) is not UUID or not self.target_id.int
                or type(self.policy) is not ReadPolicy):
            raise EgressDenied("Invalid egress binding")
        object.__setattr__(self, "addresses", validate_ipv4_answers(self.addresses))

    @property
    def digest(self):
        data = {"version": "ipv4-egress-v1", "target": str(self.target_id),
                "policy": self.policy.digest, "addresses": self.addresses}
        return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()

    def resolve(self, hostname: str) -> tuple[str, ...]:
        """IPv4-only OS name resolution, exact absolute DNS name, no fallback.

        Check every returned IPv4 answer, including mixed or unexpected answers.
        OS NSS may use local configuration; this is not DNSSEC validation. A
        bounded broker supervisor must cover the blocking getaddrinfo call.
        """
        if type(hostname) is not str or hostname != self.policy.scope.origin[8:]:
            raise EgressDenied("Hostname outside egress binding")
        try:
            records = socket.getaddrinfo(hostname + ".", 443, socket.AF_INET,
                                         socket.SOCK_STREAM, socket.IPPROTO_TCP)
            if type(records) is not list or not 1 <= len(records) <= 16:
                raise ValueError("Unexpected resolver result")
            addresses = []
            for family, kind, protocol, _, endpoint in records:
                if (family != socket.AF_INET or kind != socket.SOCK_STREAM
                        or protocol != socket.IPPROTO_TCP or type(endpoint) is not tuple
                        or len(endpoint) != 2 or endpoint[1] != 443):
                    raise ValueError("Unexpected resolver result")
                addresses.append(endpoint[0])
            result = validate_ipv4_answers(tuple(addresses))
            if not set(result).issubset(self.addresses):
                raise ValueError("Unapproved destination")
            return result
        except (OSError, ValueError, TypeError, OverflowError):
            raise EgressDenied("Destination resolution denied") from None

    def permits_dial(self, hostname, address, path, port, method):
        return (type(hostname) is str and hostname == self.policy.scope.origin[8:]
                and type(address) is str and address in self.addresses
                and type(path) is str and type(port) is int and port == 443
                and self.policy.scope.matches(self.policy.scope.origin + path, method))
