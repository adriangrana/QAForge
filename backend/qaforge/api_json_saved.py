"""Canonical, bounded synthetic contract storage representation.

Only executable schema fields survive; descriptive metadata is discarded.
This is not a storage facility for customer data, credentials or external APIs.
"""
import json
from hashlib import sha256
import re

from .api_json_contract import compile_contract, parse, MAX_BYTES


def name_value(value):
    if (type(value) is not str or not re.fullmatch(r"[ -~]{1,80}", value)
            or value != value.strip()):
        raise ValueError("Invalid synthetic contract name")
    return value


def canonical_contract(raw):
    compile_contract(raw)
    spec = parse(raw)
    spec.pop("info", None)
    for entry in spec["paths"].values():
        for response in entry["get"]["responses"].values():
            response.pop("description", None)
            schema = response["content"]["application/json"]["schema"]
            # The supported schema semantics do not depend on required-field order.
            schema["required"].sort()
            schema.setdefault("additionalProperties", True)
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                           allow_nan=False).encode("ascii")
    if len(canonical) > MAX_BYTES:
        raise ValueError("Canonical contract exceeds limit")
    digest, operations = compile_contract(canonical)
    return canonical, digest, len(operations)


def verify_saved(raw, digest, count):
    if type(raw) is not bytes or type(count) is not int:
        raise ValueError("Invalid saved contract")
    canonical, actual, operations = canonical_contract(raw)
    if canonical != raw or actual != digest or sha256(raw).hexdigest() != digest or operations != count:
        raise ValueError("Saved contract integrity mismatch")
    return raw
