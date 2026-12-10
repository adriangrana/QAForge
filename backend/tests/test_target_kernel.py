"""Independent ruleset inspection negatives; no live networking."""
from copy import deepcopy
import json

import pytest

from qaforge.target_firewall import TABLE
from qaforge.target_kernel import require_empty_ruleset, verify_ruleset

ADDRESSES = ("1.1.1.1", "8.8.8.8")


def match(left, right, op="=="):
    return {"match": {"left": left, "op": op, "right": right}}


def payload(protocol, field):
    return {"payload": {"protocol": protocol, "field": field}}


def ruleset(addresses=ADDRESSES):
    identity = {"family": "inet", "table": TABLE}
    result = [{"metainfo": {"json_schema_version": 1}},
              {"table": {"family": "inet", "name": TABLE, "handle": 1}}]
    for chain in ("input", "output", "forward"):
        result.append({"chain": {**identity, "name": chain, "type": "filter",
                                  "hook": chain, "prio": 0, "policy": "drop", "handle": 2}})
        if chain != "forward":
            right = {"set": list(addresses)} if len(addresses) > 1 else addresses[0]
            state = {"set": ["new", "established"]} if chain == "output" else "established"
            result.append({"rule": {**identity, "chain": chain, "handle": 3, "expr": [
                match(payload("ip", "daddr" if chain == "output" else "saddr"), right),
                match(payload("tcp", "dport" if chain == "output" else "sport"), 443),
                match({"ct": {"key": "state"}}, state, "in"),
                {"counter": {"packets": 0, "bytes": 0}}, {"accept": None}]}})
        result.append({"rule": {**identity, "chain": chain, "handle": 4,
                                "expr": [{"counter": {"packets": 0, "bytes": 0}}, {"drop": None}]}})
    return {"nftables": result}


def raw(obj):
    return json.dumps(obj).encode("ascii")


def test_exact_rules_and_stable_digest():
    data = ruleset()
    expected = verify_ruleset(raw(data), ADDRESSES)
    assert len(expected) == 64
    for entry in data["nftables"]:
        if "rule" in entry:
            entry["rule"]["handle"] += 10
            for expr in entry["rule"]["expr"]:
                if "counter" in expr:
                    expr["counter"] = {"packets": 100, "bytes": 1234}
    assert verify_ruleset(raw(data), ADDRESSES) == expected
    assert verify_ruleset(raw(ruleset(("1.1.1.1",))), ("1.1.1.1",)) != expected


@pytest.mark.parametrize("kind", ["extra_table", "extra_rule", "extra_chain", "extra_set",
    "wrong_family", "wrong_hook", "wrong_priority", "accept_policy", "wrong_ip",
    "wrong_port", "wrong_protocol", "port_operator", "negated", "extra_state", "wrong_input_state",
    "early_accept", "missing_counter", "wrong_verdict", "wrong_order", "missing_forward",
    "malformed_counter", "unknown_expression", "wrong_table"])
def test_kernel_ruleset_denials(kind):
    data = deepcopy(ruleset())
    entries = data["nftables"]
    inp = next(e["rule"] for e in entries if "rule" in e and e["rule"]["chain"] == "input")
    out = next(e["rule"] for e in entries if "rule" in e and e["rule"]["chain"] == "output")
    chain = next(e["chain"] for e in entries if "chain" in e and e["chain"]["name"] == "output")
    if kind == "extra_table": entries.append({"table": {"family": "ip", "name": "other"}})
    elif kind == "extra_rule": entries.append({"rule": deepcopy(out)})
    elif kind == "extra_chain": entries.append({"chain": {**chain, "name": "extra"}})
    elif kind == "extra_set": entries.append({"set": {"name": "extra"}})
    elif kind == "wrong_family": out["family"] = "ip6"
    elif kind == "wrong_hook": chain["hook"] = "prerouting"
    elif kind == "wrong_priority": chain["prio"] = -10
    elif kind == "accept_policy": chain["policy"] = "accept"
    elif kind == "wrong_ip": out["expr"][0]["match"]["right"] = {"set": ["1.1.1.1", "9.9.9.9"]}
    elif kind == "wrong_port": out["expr"][1]["match"]["right"] = 8443
    elif kind == "wrong_protocol": out["expr"][1]["match"]["left"]["payload"]["protocol"] = "udp"
    elif kind == "port_operator": out["expr"][1]["match"]["op"] = "in"
    elif kind == "negated": out["expr"][0]["match"]["op"] = "!="
    elif kind == "extra_state": out["expr"][2]["match"]["right"]["set"].append("related")
    elif kind == "wrong_input_state": inp["expr"][2]["match"]["right"] = "new"
    elif kind == "early_accept": out["expr"].insert(0, {"accept": None})
    elif kind == "missing_counter": del out["expr"][3]
    elif kind == "wrong_verdict": out["expr"][-1] = {"drop": None}
    elif kind == "wrong_order":
        i = next(i for i, e in enumerate(entries) if e.get("rule") is out)
        entries[i], entries[i+1] = entries[i+1], entries[i]
    elif kind == "missing_forward": entries[:] = [e for e in entries if e.get("chain", {}).get("name") != "forward"]
    elif kind == "malformed_counter": out["expr"][3]["counter"]["packets"] = True
    elif kind == "unknown_expression": out["expr"][0]["match"]["left"] = {"meta": {"key": "mark"}}
    elif kind == "wrong_table": out["table"] = "other"
    with pytest.raises(ValueError):
        verify_ruleset(raw(data), ADDRESSES)


def test_empty_ruleset_and_invalid_input():
    require_empty_ruleset(b'{"nftables":[{"metainfo":{"json_schema_version":1}}]}')
    with pytest.raises(ValueError):
        require_empty_ruleset(raw(ruleset()))
    for invalid in (b'', b'{"nftables":[],"nftables":[]}', b'{"nftables":[{"metainfo":{"json_schema_version":2}}]}'):
        with pytest.raises(ValueError):
            require_empty_ruleset(invalid)
    with pytest.raises(ValueError):
        verify_ruleset(raw(ruleset(("127.0.0.1",))), ("127.0.0.1",))

def test_routed_fixture_snapshot_exact_counters():
    from base64 import b64decode
    from hashlib import sha256
    from target_firewall_control import fixture_snapshot

    address = "172.20.0.2"
    data = ruleset((address,))
    before = fixture_snapshot(raw(data), address, "net:[42]")
    assert (before["accepted"], before["denied"]) == (0, 0)
    out = [e["rule"] for e in data["nftables"]
           if e.get("rule", {}).get("chain") == "output"]
    out[0]["expr"][3]["counter"] = {"packets": 8, "bytes": 480}
    out[1]["expr"][0]["counter"] = {"packets": 3, "bytes": 180}
    after = fixture_snapshot(raw(data), address, "net:[42]")
    assert (after["accepted"], after["denied"]) == (8, 3)
    assert before["policy_sha256"] == after["policy_sha256"]
    assert before["snapshot_sha256"] != after["snapshot_sha256"]
    assert b64decode(after["snapshot_base64"]) == raw(data)
    assert sha256(raw(data)).hexdigest() == after["snapshot_sha256"]
    # The fixture path never becomes a public policy exception.
    with pytest.raises(ValueError):
        verify_ruleset(raw(data), (address,))


@pytest.mark.parametrize("kind", ["wrong_ip", "extra_table", "wrong_input",
                                  "wrong_forward", "wrong_namespace", "public_ip"])
def test_routed_fixture_snapshot_denials(kind):
    from target_firewall_control import fixture_snapshot
    address = "172.20.0.2"
    namespace = "net:[42]"
    data = ruleset((address,))
    if kind == "wrong_ip":
        address = "172.20.0.3"
    elif kind == "extra_table":
        data["nftables"].append({"table": {"family": "inet", "name": "unexpected"}})
    elif kind == "wrong_input":
        next(e["rule"] for e in data["nftables"]
             if e.get("rule", {}).get("chain") == "input")["expr"][2]["match"]["right"] = "new"
    elif kind == "wrong_forward":
        next(e["chain"] for e in data["nftables"]
             if e.get("chain", {}).get("name") == "forward")["policy"] = "accept"
    elif kind == "wrong_namespace":
        namespace = "host"
    elif kind == "public_ip":
        address = "1.1.1.1"
        data = ruleset((address,))
    with pytest.raises(ValueError):
        fixture_snapshot(raw(data), address, namespace)

