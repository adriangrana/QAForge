"""Bounded scalar assertions, without evaluation of user-supplied code.

This intentionally supports a small JSON Schema subset. Unsupported keywords
and contradictory limits are rejected at compilation.
"""
TYPES = {"string": str, "integer": int, "boolean": bool, "null": type(None)}
MAX_STRING = 256
MAX_BOUND = 10**12
MAX_ENUM = 16


def scalar(value, name):
    return type(value) is TYPES[name] and (name != "string" or len(value) <= MAX_STRING)


def matches(value, rule):
    """Call only for a value already verified against its scalar type."""
    if "const" in rule and value != rule["const"]:
        return False
    if "enum" in rule and value not in rule["enum"]:
        return False
    if "minimum" in rule and value < rule["minimum"]:
        return False
    if "maximum" in rule and value > rule["maximum"]:
        return False
    if "exclusiveMinimum" in rule and value <= rule["exclusiveMinimum"]:
        return False
    if "exclusiveMaximum" in rule and value >= rule["exclusiveMaximum"]:
        return False
    if "minLength" in rule and len(value) < rule["minLength"]:
        return False
    if "maxLength" in rule and len(value) > rule["maxLength"]:
        return False
    return True


def validate_rule(rule):
    if type(rule) is not dict or type(rule.get("type")) is not str or rule["type"] not in TYPES:
        raise ValueError("Unsupported scalar schema")
    name = rule["type"]
    permitted = {"type", "const", "enum"}
    if name == "integer":
        permitted |= {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"}
    elif name == "string":
        permitted |= {"minLength", "maxLength"}
    if set(rule) - permitted:
        raise ValueError("Unsupported scalar keyword")
    if "const" in rule and not scalar(rule["const"], name):
        raise ValueError("Invalid scalar constant")
    if "enum" in rule:
        values = rule["enum"]
        if (type(values) is not list or not 1 <= len(values) <= MAX_ENUM
                or any(not scalar(v, name) for v in values) or len(set(values)) != len(values)):
            raise ValueError("Invalid bounded scalar enum")
    if name == "integer":
        for key in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
            if key in rule and (type(rule[key]) is not int or abs(rule[key]) > MAX_BOUND):
                raise ValueError("Invalid integer bound")
        low = max([v for v in (rule.get("minimum"),
                    rule["exclusiveMinimum"] + 1 if "exclusiveMinimum" in rule else None) if v is not None],
                  default=None)
        high = min([v for v in (rule.get("maximum"),
                    rule["exclusiveMaximum"] - 1 if "exclusiveMaximum" in rule else None) if v is not None],
                   default=None)
        if low is not None and high is not None and low > high:
            raise ValueError("Contradictory integer bounds")
    if name == "string":
        for key in ("minLength", "maxLength"):
            if key in rule and (type(rule[key]) is not int or not 0 <= rule[key] <= MAX_STRING):
                raise ValueError("Invalid string length bound")
        if rule.get("minLength", 0) > rule.get("maxLength", MAX_STRING):
            raise ValueError("Contradictory string length bounds")
    if "const" in rule and not matches(rule["const"], rule):
        raise ValueError("Constant contradicts scalar constraints")
    if "enum" in rule and not any(matches(v, rule) for v in rule["enum"]):
        raise ValueError("No enum member satisfies scalar constraints")
