"""Inactive, trusted renderer for a dedicated Linux connector namespace.

No subprocess, firewall mutation or live runtime activation. Install only in
an independently owned, disposable namespace before starting unprivileged I/O.
The connector needs no DNS, database connection or other IP network access.
"""
from ipaddress import IPv4Address


TABLE = "qaforge_egress"


def _addresses(addresses):
    if type(addresses) is not tuple or not 1 <= len(addresses) <= 16:
        raise ValueError("Invalid firewall address set")
    result = set()
    for value in addresses:
        if type(value) is not str:
            raise ValueError("Invalid firewall address")
        address = IPv4Address(value)
        if str(address) != value:
            raise ValueError("Invalid firewall address")
        result.add(address)
    return tuple(str(address) for address in sorted(result))


def _render(addresses):
    # Private renderer also used by the internal-network fixture. Only the
    # public-address wrapper is eligible for a real reviewed destination set.
    approved = ", ".join(_addresses(addresses))
    return f"""table inet {TABLE} {{
    chain output {{
        type filter hook output priority 0; policy drop;
        ip daddr {{ {approved} }} tcp dport 443 ct state {{ new, established }} counter accept
        counter drop
    }}
    chain input {{
        type filter hook input priority 0; policy drop;
        ip saddr {{ {approved} }} tcp sport 443 ct state established counter accept
        counter drop
    }}
    chain forward {{
        type filter hook forward priority 0; policy drop;
        counter drop
    }}
}}
"""


def render_public_firewall(addresses):
    """Default-deny IPv4 TCP/443 only; all IPv6 and UDP denied.

    Call with independently reviewed addresses from the trusted EgressBinding.
    The namespace must be fresh, with no inherited sockets or other rules.
    Never install on the host network, browser, API or PostgreSQL namespace.
    This text alone is not proof of enforcement.
    """
    # Keep the application and kernel-plan public-address checks identical.
    from .target_scope import validate_ipv4_answers
    return _render(validate_ipv4_answers(addresses))
