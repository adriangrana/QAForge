"""Independent, fail-closed inspection of the complete nftables JSON ruleset.

The renderer is not an oracle for inspection. Match the exact allowed semantic
shape, including hooks, priority, rule order, IP set, TCP port, conntrack state
and terminal verdicts. Unknown kernel objects/expressions are rejected.
No subprocess or network access in this module.
"""
from hashlib import sha256
import json

from .target_firewall import TABLE
from .target_scope import validate_ipv4_answers

MAX_RULESET_BYTES = 65536
CHAINS = ("input", "output", "forward")


def _deny():
    raise ValueError("Unexpected kernel firewall ruleset")


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _deny()
        result[key] = value
    return result


def _objects(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RULESET_BYTES:
        _deny()
    data = json.loads(raw, object_pairs_hook=_pairs)
    if type(data) is not dict or set(data) != {"nftables"} or type(data["nftables"]) is not list:
        _deny()
    objects = []
    metadata = False
    for entry in data["nftables"]:
        if type(entry) is not dict or len(entry) != 1:
            _deny()
        kind, obj = next(iter(entry.items()))
        if type(obj) is not dict:
            _deny()
        if kind == "metainfo":
            if metadata or type(obj.get("json_schema_version")) is not int or obj["json_schema_version"] != 1:
                _deny()
            metadata = True
            continue
        obj = dict(obj)
        if "handle" in obj:
            if type(obj["handle"]) is not int or obj["handle"] <= 0:
                _deny()
            del obj["handle"]
        objects.append((kind, obj))
    return objects


def require_empty_ruleset(raw):
    if _objects(raw):
        _deny()


def _members(value):
    if type(value) is str:
        return (value,)
    if (type(value) is dict and set(value) == {"set"}
            and type(value["set"]) is list and value["set"]
            and all(type(v) is str for v in value["set"])
            and len(set(value["set"])) == len(value["set"])):
        return tuple(sorted(value["set"]))
    _deny()


def _match(expr, left, operators=("==", "in")):
    if type(expr) is not dict or set(expr) != {"match"}:
        _deny()
    m = expr["match"]
    if (type(m) is not dict or set(m) != {"op", "left", "right"}
            or m["left"] != left or m["op"] not in operators):
        _deny()
    return m["right"]


def _counter(expr):
    if type(expr) is not dict or set(expr) != {"counter"}:
        _deny()
    c = expr["counter"]
    if (type(c) is not dict or set(c) != {"packets", "bytes"}
            or any(type(v) is not int or v < 0 for v in c.values())):
        _deny()


def _allow(expr, chain, addresses):
    if type(expr) is not list or len(expr) != 5:
        _deny()
    address_field, port_field = ("daddr", "dport") if chain == "output" else ("saddr", "sport")
    ips = _members(_match(expr[0], {"payload": {"protocol": "ip", "field": address_field}}))
    if ips != addresses:
        _deny()
    port = _match(expr[1], {"payload": {"protocol": "tcp", "field": port_field}}, ("==",))
    if type(port) is not int or port != 443:
        _deny()
    states = _members(_match(expr[2], {"ct": {"key": "state"}}))
    if states != (("established", "new") if chain == "output" else ("established",)):
        _deny()
    _counter(expr[3])
    if expr[4] != {"accept": None}:
        _deny()


def _drop(expr):
    if type(expr) is not list or len(expr) != 2 or expr[1] != {"drop": None}:
        _deny()
    _counter(expr[0])


def verify_ruleset(raw, addresses):
    """Return a stable semantic digest only after verifying every kernel object.

    Dynamic counter values and kernel-assigned handles are deliberately excluded
    from the digest. The raw kernel snapshot hash is separately retained.
    """
    digest, _ = _verify_policy(raw, validate_ipv4_answers(addresses))
    return digest


def _verify_policy(raw, approved):
    """Internal semantic parser; caller must validate the address policy first.

    Public entrypoint always applies public-address validation. Only the
    disposable fixture uses this private parser with its own address policy.
    """
    chains = set()
    tables = 0
    rules = {chain: [] for chain in CHAINS}
    for kind, obj in _objects(raw):
        if kind == "table":
            if obj != {"family": "inet", "name": TABLE}:
                _deny()
            tables += 1
        elif kind == "chain":
            name = obj.get("name")
            if name not in CHAINS or name in chains or obj != {
                "family": "inet", "table": TABLE, "name": name,
                "type": "filter", "hook": name, "prio": 0, "policy": "drop"
            } or type(obj["prio"]) is not int:
                _deny()
            chains.add(name)
        elif kind == "rule":
            if (set(obj) != {"family", "table", "chain", "expr"}
                    or obj["family"] != "inet" or obj["table"] != TABLE or obj["chain"] not in CHAINS):
                _deny()
            rules[obj["chain"]].append(obj["expr"])
        else:
            _deny()
    if tables != 1 or chains != set(CHAINS):
        _deny()
    for chain in CHAINS:
        expected = 1 if chain == "forward" else 2
        if len(rules[chain]) != expected:
            _deny()
        if chain != "forward":
            _allow(rules[chain][0], chain, approved)
        _drop(rules[chain][-1])
    signature = {"schema": "qaforge-kernel-ipv4-https-v1", "table": TABLE,
                 "chains": list(CHAINS), "priority": 0, "policy": "drop",
                 "addresses": list(approved), "port": 443,
                 "output_states": ["established", "new"], "input_states": ["established"]}
    digest = sha256(json.dumps(signature, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
    counters = {
        "accepted": rules["output"][0][3]["counter"]["packets"],
        "denied": rules["output"][1][0]["counter"]["packets"],
    }
    return digest, counters
