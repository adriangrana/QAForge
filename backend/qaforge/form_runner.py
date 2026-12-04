"""Browser adapter for an explicitly authorized stateless fixture form."""
import hashlib
import tempfile
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

from .form_contract import (FORM_SCOPE, FORM_PAGE, FORM_ROUTE, FIELDS,
                            generate_cases, decode_payload, classification)
from .http_fixture import ORIGIN, allowed
from .browser_policy import NavigationGate
from .observation_policy import page_error, approved_evidence_document


def permit_submission(request, authorized, posts):
    return (authorized is not None and posts == 0 and request.method == "POST"
            and request.url == ORIGIN + FORM_ROUTE and request.is_navigation_request()
            and decode_payload(request.post_data_buffer, request.headers.get("content-type")) == authorized)


def run_forms(browser, report, max_requests, step, check, emit, replay_case=None, evidence_dir=None):
    """Discover the fixed schema in the real DOM, then execute generated cases."""
    page_url, submit_url = ORIGIN + FORM_PAGE, ORIGIN + FORM_ROUTE

    def execute(index, case=None, attempt=None, capture_status=None):
        context = browser.new_context(service_workers="block", accept_downloads=False)
        authorized = None
        posts = 0

        def allowed_request(r):
            nonlocal posts
            if r.method == "GET" and r.url == page_url and allowed(r.url):
                return True
            if permit_submission(r, authorized, posts):
                posts += 1
                return True
            return False

        try:
            page = context.new_page()
            gate = NavigationGate(page, report, max_requests)
            context.route("**/*", lambda route: gate.route(route, allowed_request=allowed_request,
                                                          reason="form scope or payload"))
            context.route_web_socket("**/*", gate.websocket)
            errors = []
            page.on("pageerror", lambda e: errors.append(page_error(e)))
            timeout = step()
            gate.arm(page_url)
            emit("navigation_started", url=page_url)
            response = page.goto(page_url, wait_until="load", timeout=timeout)
            check()
            gate.verify(page_url)
            if response is None or response.status != 200 or page.url != page_url or errors:
                raise RuntimeError("Fixture form page unavailable")
            emit("navigation_verified", url=page_url, http_status=response.status)
            forms = page.locator("form")
            if forms.count() != 1:
                raise RuntimeError("Unknown or ambiguous form")
            form = forms.first
            schema = form.evaluate("""f => ({
              id:f.id, method:f.method, action:f.action, enctype:f.enctype,
              attrs:f.getAttributeNames().sort(),
              controlAttrs:Array.from(f.elements).map(e=>e.getAttributeNames().sort()),
              fields:Array.from(f.querySelectorAll('input')).map(e=>({
                name:e.name,type:e.type,required:e.required,minlength:e.minLength,maxlength:e.maxLength})),
              controls:Array.from(f.elements).map(e=>[e.tagName,e.name,e.id,e.type,e.formNoValidate||false])
            })""")
            fields = {e["name"]: {k:v for k,v in e.items() if k != "name"} for e in schema["fields"]}
            if (schema["id"] != "fixture-form" or schema["method"] != "post"
                    or schema["action"] != submit_url
                    or schema["enctype"] != "application/x-www-form-urlencoded"
                    or schema["attrs"] != ["action", "id", "method"]
                    or schema["controlAttrs"] != [["maxlength", "minlength", "name", "required", "type"],
                                                   ["name", "required", "type"],
                                                   ["formnovalidate", "id", "type"]]
                    or fields != FIELDS
                    or schema["controls"] != [["INPUT","name","","text",False],
                                              ["INPUT","email","","email",False],
                                              ["BUTTON","","fixture-submit","submit",True]]):
                raise RuntimeError("Unknown fixture form action or fields")
            plan = generate_cases(fields)
            selected = plan[index]
            if case is not None and selected != case:
                raise RuntimeError("Form schema changed")
            emit("form_case_started", url=submit_url, attempt=attempt)
            for field in ("name", "email"):
                gate.check()
                control = form.locator('input[name="' + field + '"]')
                if control.count() != 1:
                    raise RuntimeError("Ambiguous input")
                control.fill(selected[field], timeout=step())
                if control.input_value(timeout=1000) != selected[field]:
                    raise RuntimeError("Form value not applied")
            button = form.locator("#fixture-submit")
            if button.count() != 1:
                raise RuntimeError("Ambiguous submit action")
            timeout = step()
            authorized = {k: selected[k] for k in ("name", "email")}
            gate.arm(submit_url, "POST")
            with page.expect_response(
                lambda r: r.url == submit_url and r.request.method == "POST"
                and r.request.is_navigation_request(), timeout=timeout
            ) as pending:
                button.click(timeout=timeout)
            response = pending.value
            check()
            if posts != 1 or response.status not in (200, 400, 409, 500) or errors:
                raise RuntimeError("Unverified form submission")
            page.wait_for_load_state("load", timeout=timeout)
            check()
            gate.verify(submit_url)
            if errors:
                raise RuntimeError("Unverified form response page")
            emit("form_submitted", url=submit_url, http_status=response.status, attempt=attempt)
            image = None
            if capture_status is not None and response.status == capture_status:
                try:
                    if approved_evidence_document(page, response.status):
                        image = page.screenshot(timeout=min(1000, timeout), animations="disabled")
                    else:
                        image = b""
                except PlaywrightError:
                    pass
                check()
            gate.finish()
            return selected, response.status, image
        finally:
            context.close()

    if replay_case is not None:
        plan = generate_cases(FIELDS)
        index = next((i for i, case in enumerate(plan) if case["id"] == replay_case), None)
        if index is None:
            raise ValueError("Unknown form replay case")
        result = {"id": replay_case, "observations": []}
        report["form_replay"] = result
        for attempt in (1, 2):
            _, status, _ = execute(index, plan[index], attempt)
            result["observations"].append(status)
        return

    suite = {"contract": FORM_SCOPE, "cases": []}
    report["form_suite"] = suite
    captured = False
    for index in range(len(generate_cases(FIELDS))):
        case, observed, _ = execute(index)
        result = {"id": case["id"], "expected": case["expected"], "observed": observed,
                  "replays": [], "classification": "suspected"}
        suite["cases"].append(result)
        image = None
        if observed != case["expected"]:
            for attempt in (1, 2):
                capture = observed if attempt == 2 and evidence_dir is not None and not captured else None
                _, status, image = execute(index, case, attempt, capture_status=capture)
                result["replays"].append(status)
        result["classification"] = classification(case["expected"], observed, result["replays"])
        result["evidence"] = []
        result["evidence_omission"] = "case not confirmed"
        if result["classification"] == "confirmed":
            emit("form_finding_confirmed", url=submit_url, http_status=observed)
            result["evidence_omission"] = ("evidence directory not requested" if evidence_dir is None
                else "form evidence limit reached" if captured else
                "unapproved evidence document omitted" if image == b"" else "fixture screenshot capture failed")
            if image is not None and image.startswith(b"\x89PNG\r\n\x1a\n") and 8 <= len(image) <= 524288:
                root = Path(evidence_dir)
                root.mkdir(parents=True, exist_ok=True)
                folder = Path(tempfile.mkdtemp(prefix="http-evidence-", dir=root))
                digest = hashlib.sha256(image).hexdigest()
                artifact = folder / (digest + ".png")
                artifact.write_bytes(image)
                result["evidence"].append({"kind": "fixture_screenshot",
                    "file": artifact.relative_to(root).as_posix(), "sha256": digest,
                    "bytes": len(image), "replay": 2})
                result["evidence_omission"] = None
                captured = True
