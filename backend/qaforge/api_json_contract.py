"""Strict bounded OpenAPI subset for a fixed synthetic JSON service only."""
from hashlib import sha256
import json
import re

ORIGIN = "http://qaforge-api.invalid"
PATHS = ("/api/health", "/api/inventory", "/api/version")
MAX_BYTES = 16384
TYPES = {"string": str, "integer": int, "boolean": bool, "null": type(None)}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _unsupported_number(_):
    raise ValueError("Only integer JSON numbers supported")


def parse(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES:
        raise ValueError("Invalid bounded JSON")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=_unsupported_number, parse_float=_unsupported_number)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("Invalid bounded JSON") from None


def _object(value, required, optional=()):
    if type(value) is not dict or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise ValueError("Unsupported contract object")


def _scalar(value, name):
    return type(value) is TYPES[name] and (name != "string" or len(value) <= 256)


def compile_contract(raw):
    spec = parse(raw)
    _object(spec, ("openapi", "servers", "paths"), ("info",))
    if spec["openapi"] != "3.1.0" or spec["servers"] != [{"url": ORIGIN}]:
        raise ValueError("Fixed synthetic origin and OpenAPI 3.1.0 required")
    if "info" in spec:
        _object(spec["info"], ("title", "version"))
        if any(type(v) is not str or not 1 <= len(v) <= 80 for v in spec["info"].values()):
            raise ValueError("Invalid contract info")
    paths = spec["paths"]
    if type(paths) is not dict or not paths or set(paths) - set(PATHS):
        raise ValueError("Unsupported synthetic paths")
    operations = []
    for path, entry in sorted(paths.items()):
        _object(entry, ("get",))
        _object(entry["get"], ("responses",))
        responses = entry["get"]["responses"]
        if type(responses) is not dict or not 1 <= len(responses) <= 8:
            raise ValueError("Invalid response declarations")
        compiled = {}
        for code, response in responses.items():
            if not re.fullmatch(r"[2-5][0-9]{2}", code):
                raise ValueError("Exact status code required")
            _object(response, ("content",), ("description",))
            if "description" in response and (type(response["description"]) is not str or len(response["description"]) > 256):
                raise ValueError("Invalid response description")
            _object(response["content"], ("application/json",))
            media = response["content"]["application/json"]
            _object(media, ("schema",))
            schema = media["schema"]
            _object(schema, ("type", "properties", "required"), ("additionalProperties",))
            props, required = schema["properties"], schema["required"]
            if (schema["type"] != "object" or type(props) is not dict or not 1 <= len(props) <= 16
                    or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", k) for k in props)
                    or type(required) is not list or any(type(k) is not str or k not in props for k in required)
                    or len(set(required)) != len(required)
                    or type(schema.get("additionalProperties", True)) is not bool):
                raise ValueError("Unsupported object schema")
            for rule in props.values():
                _object(rule, ("type",), ("const",))
                name = rule["type"]
                if type(name) is not str or name not in TYPES or ("const" in rule and not _scalar(rule["const"], name)):
                    raise ValueError("Unsupported scalar schema")
            compiled[int(code)] = schema
        operations.append((path, compiled))
    return sha256(raw).hexdigest(), operations


def assess(status, content_type, body, responses):
    """No response body, arbitrary property name or expected value is returned."""
    if type(status) is not int or status not in responses:
        return "undeclared_status"
    if content_type != "application/json":
        return "invalid_media_type"
    try:
        value = parse(body)
    except ValueError:
        return "invalid_json"
    schema = responses[status]
    if type(value) is not dict:
        return "schema_mismatch"
    props = schema["properties"]
    if any(key not in value for key in schema["required"]):
        return "schema_mismatch"
    if not schema.get("additionalProperties", True) and value.keys() - props.keys():
        return "schema_mismatch"
    if any(key in value and not _scalar(value[key], rule["type"]) for key, rule in props.items()):
        return "schema_mismatch"
    if any(key in value and "const" in rule and value[key] != rule["const"] for key, rule in props.items()):
        return "value_mismatch"
    return "matched"
