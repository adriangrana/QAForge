"""Versioned, stateless synthetic form contract and bounded deterministic generator."""
import re
from urllib.parse import parse_qsl

FORM_SCOPE = "http-demo-form-v1"
FORM_ROUTE = "/form-submit"
FORM_PAGE = "/catalog"
FORM_HTML = """<form id="fixture-form" method="post" action="/form-submit">
<label>Name <input name="name" type="text" required minlength="2" maxlength="8"></label>
<label>Email <input name="email" type="email" required></label>
<button id="fixture-submit" type="submit" formnovalidate>Validate fixture</button></form>"""
FIELDS = {"name": {"type": "text", "required": True, "minlength": 2, "maxlength": 8},
          "email": {"type": "email", "required": True, "minlength": -1, "maxlength": -1}}
EMAIL = "qa@example.invalid"
RESERVED = "reserved@example.invalid"


def generate_cases(fields):
    # Reject unknown forms instead of guessing side effects or business rules.
    if fields != FIELDS:
        raise ValueError("Unapproved fixture field schema")
    lo, hi = fields["name"]["minlength"], fields["name"]["maxlength"]
    return [
        {"id": "required", "name": "", "email": "", "expected": 400},
        {"id": "invalid-email", "name": "a" * lo, "email": "invalid", "expected": 400},
        {"id": "below-min", "name": "a" * (lo - 1), "email": EMAIL, "expected": 400},
        {"id": "at-min", "name": "a" * lo, "email": EMAIL, "expected": 200},
        {"id": "at-max", "name": "a" * hi, "email": EMAIL, "expected": 200},
        {"id": "conflict", "name": "a" * lo, "email": RESERVED, "expected": 409},
    ]


def decode_payload(body, content_type):
    if (not isinstance(body, bytes) or len(body) > 256
            or content_type != "application/x-www-form-urlencoded"):
        return None
    try:
        pairs = parse_qsl(body.decode("ascii"), keep_blank_values=True,
                          strict_parsing=True, errors="strict", max_num_fields=2)
    except (ValueError, UnicodeError):
        return None
    if len(pairs) != 2 or {k for k, _ in pairs} != {"name", "email"}:
        return None
    values = dict(pairs)
    if not any(all(values[k] == c[k] for k in ("name", "email")) for c in generate_cases(FIELDS)):
        return None
    return values


def server_status(values, defective):
    # Actual server rules are independent of expected case statuses.
    name, email = values["name"], values["email"]
    if not 2 <= len(name) <= 8 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return 400
    if email == RESERVED:
        return 409
    if defective and len(name) == 2:
        return 500
    return 200


def classification(expected, observed, replays):
    if observed == expected:
        return "passed"
    return "confirmed" if replays == [observed, observed] else "diverged"


def validate_suite(suite, audit):
    if not isinstance(suite, dict) or set(suite) != {"contract", "cases"} or suite["contract"] != FORM_SCOPE:
        raise ValueError("Invalid form suite")
    cases = suite["cases"]
    planned = generate_cases(FIELDS)
    if not isinstance(cases, list) or len(cases) != len(planned):
        raise ValueError("Incomplete form suite")
    posts = 0
    evidence_count = 0
    for case, plan in zip(cases, planned):
        if (not isinstance(case, dict) or set(case) not in ({"id", "expected", "observed", "replays", "classification"},
                    {"id", "expected", "observed", "replays", "classification", "evidence", "evidence_omission"})
                or case["id"] != plan["id"] or case["expected"] != plan["expected"]
                or type(case["observed"]) is not int or case["observed"] not in (200, 400, 409, 500)
                or not isinstance(case["replays"], list)
                or any(type(s) is not int or s not in (200, 400, 409, 500) for s in case["replays"])):
            raise ValueError("Invalid form observation")
        if len(case["replays"]) != (0 if case["observed"] == case["expected"] else 2):
            raise ValueError("Incomplete form reproduction")
        if case["classification"] != classification(case["expected"], case["observed"], case["replays"]):
            raise ValueError("Invalid form classification")
        if "evidence" in case:
            evidence = case["evidence"]
            omission = case["evidence_omission"]
            if not isinstance(evidence, list) or len(evidence) > 1:
                raise ValueError("Invalid form evidence count")
            if evidence:
                item = evidence[0]
                if (case["classification"] != "confirmed" or omission is not None
                        or not isinstance(item, dict)
                        or set(item) != {"kind", "file", "sha256", "bytes", "replay"}
                        or item["kind"] != "fixture_screenshot" or type(item["replay"]) is not int or item["replay"] != 2
                        or type(item["bytes"]) is not int or not 8 <= item["bytes"] <= 524288
                        or not isinstance(item["sha256"], str)
                        or not re.fullmatch(r"[a-f0-9]{64}", item["sha256"])
                        or not isinstance(item["file"], str)
                        or not re.fullmatch(r"http-evidence-[A-Za-z0-9_-]+/" + item["sha256"] + r"\.png", item["file"])):
                    raise ValueError("Invalid form evidence metadata")
                evidence_count += 1
            elif omission not in ("case not confirmed", "evidence directory not requested",
                                  "form evidence limit reached", "fixture screenshot capture failed",
                                  "unapproved evidence document omitted"):
                raise ValueError("Missing form evidence omission")
        posts += 1 + len(case["replays"])
    if evidence_count > 1:
        raise ValueError("Form evidence limit exceeded")
    if not isinstance(audit, dict) or audit.get("form_posts") != posts:
        raise ValueError("Form transport audit mismatch")
