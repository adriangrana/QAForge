"""Recognize only the observed Docker embedded-DNS NAT shape in test fixtures.

The nft JSON xt DNAT/SNAT targets are opaque: this is a shape check and
stability fingerprint, not proof of their hidden translation parameters.
Never call this compatibility adapter for public or sealed namespaces.
"""
from hashlib import sha256
import json


def _deny():
    raise ValueError("Unexpected Docker fixture DNS NAT ruleset")


def _match(protocol, field, value):
    return {"match": {"op": "==", "left": {"payload": {
        "protocol": protocol, "field": field}}, "right": value}}


def _chain(name, **fields):
    return {"family": "ip", "table": "nat", "name": name, **fields}


def _counter(expr):
    if type(expr) is not dict or set(expr) != {"counter"}:
        _deny()
    value = expr["counter"]
    if (type(value) is not dict or set(value) != {"packets", "bytes"}
            or any(type(v) is not int or v < 0 for v in value.values())):
        _deny()
    return {"counter": {"packets": 0, "bytes": 0}}


def split_fixture_ruleset(objects):
    """Split validated, handle-free kernel objects; reject unrecognized NAT.

    Empty NAT is supported for Docker configurations without embedded DNS.
    All other objects must still pass the original full policy verifier.
    """
    nat, remaining = [], []
    for kind, obj in objects:
        if obj.get("family") == "ip" and (
                (kind == "table" and obj.get("name") == "nat")
                or obj.get("table") == "nat"):
            nat.append((kind, obj))
        else:
            remaining.append((kind, obj))
    if not nat:
        return remaining, sha256(b"[]").hexdigest()
    chains = {
        "OUTPUT": _chain("OUTPUT", type="nat", hook="output", prio=-100, policy="accept"),
        "POSTROUTING": _chain("POSTROUTING", type="nat", hook="postrouting", prio=100, policy="accept"),
        "DOCKER_OUTPUT": _chain("DOCKER_OUTPUT"),
        "DOCKER_POSTROUTING": _chain("DOCKER_POSTROUTING"),
    }
    tables = 0
    seen = set()
    rules = {name: [] for name in chains}
    for kind, obj in nat:
        if kind == "table" and obj == {"family": "ip", "name": "nat"}:
            tables += 1
        elif kind == "chain":
            name = obj.get("name")
            if name not in chains or name in seen or obj != chains[name]:
                _deny()
            seen.add(name)
        elif kind == "rule":
            name = obj.get("chain")
            if (name not in rules or set(obj) != {"family", "table", "chain", "expr"}
                    or type(obj["expr"]) is not list):
                _deny()
            rules[name].append(obj["expr"])
        else:
            _deny()
    if tables != 1 or seen != set(chains):
        _deny()
    normalized = {}
    loopback = _match("ip", "daddr", "127.0.0.11")
    for chain, target in (("OUTPUT", "DOCKER_OUTPUT"), ("POSTROUTING", "DOCKER_POSTROUTING")):
        entries = rules[chain]
        if len(entries) != 1:
            _deny()
        expr = entries[0]
        if len(expr) != 3 or expr[0] != loopback or expr[2] != {"jump": {"target": target}}:
            _deny()
        normalized[chain] = [[expr[0], _counter(expr[1]), expr[2]]]
    for chain, direction, port_field, target in (
            ("DOCKER_OUTPUT", "daddr", "dport", "DNAT"),
            ("DOCKER_POSTROUTING", "saddr", "sport", "SNAT")):
        entries = rules[chain]
        if len(entries) != 2:
            _deny()
        protocols = set()
        normalized[chain] = []
        for expr in entries:
            if (len(expr) != 4 or expr[0] != _match("ip", direction, "127.0.0.11")
                    or expr[3] != {"xt": {"type": "target", "name": target}}):
                _deny()
            try:
                port = expr[1]["match"]["right"]
            except (KeyError, TypeError):
                _deny()
            if type(port) is not int or (port != 53 if target == "DNAT" else not 1024 <= port <= 65535):
                _deny()
            proto = next((p for p in ("tcp", "udp")
                          if expr[1] == _match(p, port_field, port)), None)
            if proto is None or proto in protocols:
                _deny()
            protocols.add(proto)
            normalized[chain].append([expr[0], expr[1], _counter(expr[2]), expr[3]])
    signature = {"table": "ip nat", "chains": chains, "rules": normalized}
    encoded = json.dumps(signature, sort_keys=True, separators=(",", ":")).encode("ascii")
    return remaining, sha256(encoded).hexdigest()
