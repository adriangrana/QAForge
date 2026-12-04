"""Output minimization for the fixed fixture. Not a generic PII detector.

Never persist unknown DOM text, URL parameters, JavaScript messages or exception
details. Evidence is allowed only for a fixed, independently specified document.
"""
import re
from urllib.parse import urljoin

ORIGIN = "http://qaforge-demo.invalid"
TRAP = "http://qaforge-trap.invalid/forbidden"
HEADINGS = {ORIGIN + p: h for p, h in (
    ("/", "Home"), ("/catalog", "Catalog"), ("/status", "Status"), ("/broken", "Resource")
)}
STATUS_ERROR = "Fixture status initialization failed"
VERSION = "fixture-observation-v1"


class UnsafeObservation(RuntimeError):
    """Unapproved observation; never include target content in exception text."""


def page_error(error):
    # The only known fixture oracle is an exact static string.
    return STATUS_ERROR if str(error) == STATUS_ERROR else None


def require_known_errors(errors):
    if any(error is None for error in errors):
        raise UnsafeObservation("Unapproved page error")


def heading_for(url, raw):
    if url not in HEADINGS or raw != HEADINGS[url]:
        raise UnsafeObservation("Unapproved heading")
    return HEADINGS[url]


def scoped_links(url, hrefs):
    links = set()
    denied = False
    for href in hrefs:
        try:
            dest = urljoin(url, href)
        except (ValueError, TypeError):
            denied = True
            continue
        if dest in HEADINGS or dest == TRAP:
            links.add(dest)
        else:
            denied = True
    return sorted(links), denied


def error_summary(error):
    # Do not propagate exception messages or arbitrary class names from a target.
    if isinstance(error, UnsafeObservation):
        return "UnsafeObservation", "Unapproved fixture observation omitted"
    if isinstance(error, RuntimeError):
        return "RuntimeError", "Fixture observation failed"
    if isinstance(error, ValueError):
        return "ValueError", "Fixture validation failed"
    if isinstance(error, OSError):
        return "OSError", "Fixture I/O failed"
    return "Exception", "Fixture operation failed"


def approved_evidence_document(page, status):
    """Allow only exact static evidence documents; refuse any unexpected DOM.

    Intentionally independent of the served fixture HTML, including the script.
    This is not a guarantee of screenshot redaction for arbitrary active pages.
    """
    if page.url == ORIGIN + "/broken" and status == 404:
        expected = '<h1>Resource</h1><a href="/">Home</a>'
    elif page.url == ORIGIN + "/status" and status == 200:
        expected = ('<h1>Status</h1><a href="/">Home</a>'
                    '<script>throw new Error("Fixture status initialization failed")</script>')
    elif page.url == ORIGIN + "/form-submit" and status in (200, 400, 409, 500):
        expected = f"<h1>Fixture validation result</h1><p>HTTP {status}</p>"
    else:
        return False
    return page.evaluate("""() => ({
        head:document.head.innerHTML, body:document.body.innerHTML,
        attrs:[document.documentElement.attributes.length,document.head.attributes.length,
               document.body.attributes.length], frames:window.frames.length,
        forms:document.forms.length
    })""") == {"head": '<meta charset="utf-8">', "body": expected,
               "attrs":[0,0,0], "frames":0, "forms":0}


def _require(condition):
    if not condition:
        raise ValueError("Unapproved report observation")


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _path(value):
    return isinstance(value, list) and len(value) <= 7 and all(
        isinstance(p, str) and p in HEADINGS for p in value)


def _signals(value):
    return isinstance(value, list) and all(isinstance(s, str) and (
        s == STATUS_ERROR or re.fullmatch(r"HTTP [45][0-9]{2}", s)) for s in value)


def validate_state(state):
    fields = {"id", "url", "heading", "status", "links", "signals", "path"}
    _require(isinstance(state, dict) and set(state) in (fields, fields | {"semantic"}))
    _require(_hash(state["id"]) and isinstance(state["url"], str) and state["url"] in HEADINGS)
    if "semantic" in state:
        _require(state["url"] == ORIGIN + "/catalog" and state["heading"] == "Product details"
                 and state["semantic"] == {"kind": "dialog", "id": "fixture-details", "open": True})
    else:
        _require(state["heading"] == HEADINGS[state["url"]])
    _require(type(state["status"]) is int and 100 <= state["status"] <= 599
             and _path(state["path"]) and _signals(state["signals"]))
    _require(isinstance(state["links"], list) and all(isinstance(link, str)
             and (link in HEADINGS or link == TRAP) for link in state["links"]))


def validate_completed_observations(worker):
    """Reject unknown content in newly produced completed full/replay reports.

    Existing graph, form-contract and replay validators enforce semantics.
    This validator independently limits the report vocabulary and shape.
    """
    required = {"fixture", "defective", "sandbox_requested", "status", "actions", "requests",
                "states", "transitions", "denials", "findings", "transport", "transport_audit",
                "observation_policy"}
    optional = {"semantic_version", "frontier", "form_suite", "replay_path", "observations", "form_replay"}
    _require(isinstance(worker, dict) and required <= set(worker) <= required | optional
             and worker["observation_policy"] == VERSION
             and worker["fixture"] == "http-demo-v1" and worker["status"] == "completed"
             and worker["transport"] == "fixed non-forwarding HTTP fixture"
             and type(worker["defective"]) is bool and type(worker["sandbox_requested"]) is bool)
    for count in ("actions", "requests"):
        _require(type(worker[count]) is int and worker[count] >= 0)
    audit = worker["transport_audit"]
    _require(isinstance(audit, dict) and set(audit) in (
        {"accepted", "denied", "budget_denied"}, {"accepted", "denied", "budget_denied", "form_posts"})
        and all(type(n) is int and n >= 0 for n in audit.values())
        and audit["budget_denied"] == 0)
    _require(isinstance(worker["denials"], list))
    reasons = {("request", "scope or method"), ("request", "semantic action is network-free"),
               ("action", "unapproved link omitted"), ("action", "outside fixture allowlist"),
               ("request", "form scope or payload")}
    for d in worker["denials"]:
        _require(isinstance(d, dict) and set(d) == {"source", "reason"}
                 and isinstance(d["source"], str) and isinstance(d["reason"], str)
                 and (d["source"], d["reason"]) in reasons)
    _require(isinstance(worker["states"], list) and isinstance(worker["transitions"], list)
             and isinstance(worker["findings"], list))
    for state in worker["states"]:
        validate_state(state)
    for edge in worker["transitions"]:
        fields = {"from", "to", "kind", "path"}
        _require(isinstance(edge, dict) and set(edge) in (fields, fields | {"action"})
                 and _hash(edge["from"]) and _hash(edge["to"]) and _path(edge["path"]))
        if "action" in edge:
            _require(edge["kind"] == "verified_semantic_click" and edge["action"] ==
                     {"kind":"open_dialog", "control_id":"fixture-open-details", "dialog_id":"fixture-details"})
        else:
            _require(edge["kind"] == "verified_click")
    for finding in worker["findings"]:
        _require(isinstance(finding, dict) and set(finding) == {
            "url", "oracle", "expected", "actual", "classification", "state_id", "path",
            "http_status", "replays", "replay_details", "evidence", "evidence_omission"})
        _require(isinstance(finding["url"], str) and finding["url"] in HEADINGS
                 and finding["oracle"] == "fixture-navigation-v1" and finding["expected"] == []
                 and finding["classification"] in ("confirmed", "suspected")
                 and _hash(finding["state_id"]) and _path(finding["path"])
                 and _signals(finding["actual"]) and type(finding["http_status"]) is int
                 and 100 <= finding["http_status"] <= 599)
        _require(isinstance(finding["replays"], list) and all(_signals(s) for s in finding["replays"])
                 and isinstance(finding["replay_details"], list))
        for replay in finding["replay_details"]:
            _require(isinstance(replay, dict) and set(replay) ==
                     {"state_id", "url", "path", "http_status", "signals", "matches"}
                     and _hash(replay["state_id"]) and isinstance(replay["url"], str)
                     and replay["url"] in HEADINGS and _path(replay["path"])
                     and type(replay["http_status"]) is int and 100 <= replay["http_status"] <= 599
                     and _signals(replay["signals"]) and type(replay["matches"]) is bool)
        _require(isinstance(finding["evidence"], list) and len(finding["evidence"]) <= 1
                 and finding["evidence_omission"] in (
                     None, "reproduction incomplete", "reproduction diverged",
                     "evidence directory not requested", "fixture screenshot capture failed",
                     "fixture screenshot persistence failed", "unapproved evidence document omitted"))
        for item in finding["evidence"]:
            _require(isinstance(item, dict) and set(item) == {"kind","file","sha256","bytes","replay"}
                     and item["kind"] == "fixture_screenshot" and _hash(item["sha256"])
                     and isinstance(item["file"], str)
                     and re.fullmatch(r"http-evidence-[A-Za-z0-9_-]+/[a-f0-9]{64}\.png", item["file"])
                     and type(item["bytes"]) is int and 8 <= item["bytes"] <= 524288
                     and type(item["replay"]) is int and item["replay"] == 2)
    if "semantic_version" in worker:
        _require(worker["semantic_version"] == "fixture-dialog-v1")
    if "frontier" in worker:
        from .frontier import validate_worker_frontier
        validate_worker_frontier(worker, completed=True)
    if "form_suite" in worker:
        from .form_contract import validate_suite
        validate_suite(worker["form_suite"], audit)
    if "form_replay" in worker:
        value = worker["form_replay"]
        from .form_contract import FIELDS, generate_cases
        _require(isinstance(value, dict) and set(value) == {"id", "observations"}
                 and value["id"] in [case["id"] for case in generate_cases(FIELDS)]
                 and isinstance(value["observations"], list)
                 and len(value["observations"]) == 2
                 and all(type(s) is int and s in (200, 400, 409, 500)
                         for s in value["observations"]))
    if "replay_path" in worker:
        _require(_path(worker["replay_path"]) and "observations" in worker)
    if "observations" in worker:
        _require(isinstance(worker["observations"], list) and _path(worker.get("replay_path")))
        for state in worker["observations"]:
            validate_state(state)


def validate_completed_envelope(report, *, require_version=True):
    import math
    _require(isinstance(report, dict) and set(report) == {"supervisor", "worker"})
    supervisor, worker = report["supervisor"], report["worker"]
    _require(isinstance(supervisor, dict) and set(supervisor) == {"status", "returncode", "elapsed_seconds"}
             and supervisor["status"] == "completed" and type(supervisor["returncode"]) is int
             and supervisor["returncode"] == 0
             and type(supervisor["elapsed_seconds"]) in (int, float)
             and math.isfinite(supervisor["elapsed_seconds"]) and supervisor["elapsed_seconds"] >= 0)
    _require(isinstance(worker, dict))
    if not require_version and "observation_policy" not in worker:
        # Historical trusted local imports retain their shape/digest. Validate
        # their vocabulary too, without rewriting the report.
        worker = {**worker, "observation_policy": VERSION}
    validate_completed_observations(worker)
