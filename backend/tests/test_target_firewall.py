import pytest
from qaforge.target_firewall import _render, render_public_firewall


def test_exact_default_deny_plan():
    plan = render_public_firewall(("8.8.8.8", "1.1.1.1", "8.8.8.8"))
    assert plan == render_public_firewall(("1.1.1.1", "8.8.8.8"))
    assert plan.count("policy drop;") == 3
    assert plan.count("counter accept") == 2
    assert "ip daddr { 1.1.1.1, 8.8.8.8 } tcp dport 443 ct state { new, established } counter accept" in plan
    assert "ip saddr { 1.1.1.1, 8.8.8.8 } tcp sport 443 ct state established counter accept" in plan
    assert "flush" not in plan and "udp" not in plan and "ip6" not in plan


@pytest.mark.parametrize("addresses", [(), ("127.0.0.1",), ("10.0.0.1",),
    ("169.254.169.254",), ("1.1.1.1", "192.168.1.1"), ("224.0.0.1",),
    ("192.0.2.1",), ("::1",), ("::ffff:1.1.1.1",), ("008.8.8.8",),
    ("1.1.1.1; flush ruleset",), ("1.1.1.1/24",), ["1.1.1.1"],
    ("1.1.1.1",)*17, (True,)])
def test_reject_unsafe_or_malformed_public_plan(addresses):
    with pytest.raises(ValueError):
        render_public_firewall(addresses)


def test_private_fixture_uses_same_rule_structure():
    public = render_public_firewall(("1.1.1.1",))
    assert _render(("192.0.2.2",)) == public.replace("1.1.1.1", "192.0.2.2")
