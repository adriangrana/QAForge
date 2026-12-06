"""Offline OpenAPI JSON subset preview; no execution, persistence or reference resolution."""
import json
import re

from .target_scope import ProposedReadScope

MAX_CONTRACT_BYTES = 262144
MAX_CONTRACT_PATHS = 500
METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("Nonfinite JSON value")


def _servers_match(node, origin):
    if "servers" not in node:
        return True
    servers = node["servers"]
    return (type(servers) is list and len(servers) == 1 and type(servers[0]) is dict
            and servers[0].get("url") == origin and "variables" not in servers[0])


def _has_reference(value):
    # Iterative inspection; never expand a reference or evaluate a schema.
    pending = [value]
    while pending:
        item = pending.pop()
        if type(item) is dict:
            if any(k in item for k in ("$ref", "$dynamicRef", "$recursiveRef")):
                return True
            pending.extend(item.values())
        elif type(item) is list:
            pending.extend(item)
    return False


def preview_contract(raw, scope):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_CONTRACT_BYTES or type(scope) is not ProposedReadScope:
        raise ValueError("Invalid bounded contract")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_reject_constant)
        if (type(spec) is not dict or type(spec.get("openapi")) is not str
                or not re.fullmatch(r"3\.[01]\.[0-9]{1,3}", spec["openapi"])
                or type(spec.get("paths")) is not dict or len(spec["paths"]) > MAX_CONTRACT_PATHS
                or not _servers_match(spec, scope.origin)):
            raise ValueError("Unsupported OpenAPI contract or server")
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise ValueError("Unsupported bounded OpenAPI JSON contract") from None
    eligible = []
    skipped = {key: 0 for key in ("outside_scope", "non_get", "unsupported_operation", "authentication_or_parameters", "unsupported_responses")}
    for path, item in sorted(spec["paths"].items()):
        if type(item) is not dict:
            skipped["unsupported_operation"] += 1
            continue
        skipped["non_get"] += sum(method in item for method in METHODS - {"get"})
        if "get" not in item:
            if "$ref" in item:
                skipped["unsupported_operation"] += 1
            continue
        if path not in scope.paths:
            skipped["outside_scope"] += 1
            continue
        operation = item["get"]
        if (type(operation) is not dict or "$ref" in item or not _servers_match(item, scope.origin)
                or not _servers_match(operation, scope.origin) or _has_reference(operation)):
            skipped["unsupported_operation"] += 1
            continue
        if (item.get("parameters", []) != [] or operation.get("parameters", []) != []
                or operation.get("security", spec.get("security", [])) != [] or "requestBody" in operation
                or "callbacks" in operation):
            skipped["authentication_or_parameters"] += 1
            continue
        responses = operation.get("responses")
        if type(responses) is not dict or not responses or any(
                not re.fullmatch(r"[2-5][0-9]{2}", code) or type(response) is not dict
                for code, response in responses.items()):
            skipped["unsupported_responses"] += 1
            continue
        eligible.append({"path": path, "method": "GET", "declared_statuses": sorted(map(int, responses))})
    return {"schema": "openapi-get-preview-v1", "origin": scope.origin,
            "execution_enabled": False, "persisted": False, "eligible": eligible, "skipped": skipped}
