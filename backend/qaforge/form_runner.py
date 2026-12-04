"""Browser adapter for an explicitly authorized stateless fixture form."""
from .form_contract import (FORM_SCOPE, FORM_PAGE, FORM_ROUTE, FIELDS,
                            generate_cases, decode_payload, classification)
from .http_fixture import ORIGIN, allowed


def permit_submission(request, authorized, posts):
    return (authorized is not None and posts == 0 and request.method == "POST"
            and request.url == ORIGIN + FORM_ROUTE and request.is_navigation_request()
            and decode_payload(request.post_data_buffer, request.headers.get("content-type")) == authorized)


def run_forms(browser, report, max_requests, step, check, emit, replay_case=None):
    """Discover the fixed schema in the real DOM, then execute generated cases."""
    page_url, submit_url = ORIGIN + FORM_PAGE, ORIGIN + FORM_ROUTE

    def execute(index, case=None, attempt=None):
        context = browser.new_context(service_workers="block", accept_downloads=False)
        authorized = None
        posts = 0

        def guard(route):
            nonlocal posts
            if report["requests"] >= max_requests:
                route.abort()
                return
            report["requests"] += 1
            r = route.request
            if r.method == "GET" and allowed(r.url):
                route.continue_()
            elif permit_submission(r, authorized, posts):
                posts += 1
                route.continue_()
            else:
                report["denials"].append({"source": "request", "reason": "form scope or payload"})
                route.abort()

        try:
            context.route("**/*", guard)
            context.route_web_socket("**/*", lambda ws: ws.close())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            timeout = step()
            emit("navigation_started", url=page_url)
            response = page.goto(page_url, wait_until="load", timeout=timeout)
            if response is None or response.status != 200 or page.url != page_url or errors:
                raise RuntimeError("Fixture form page unavailable")
            emit("navigation_verified", url=page_url, http_status=response.status)
            forms = page.locator("form")
            if forms.count() != 1:
                raise RuntimeError("Unknown or ambiguous form")
            form = forms.first
            schema = form.evaluate("""f => ({
              id:f.id, method:f.method, action:f.action, enctype:f.enctype,
              fields:Array.from(f.querySelectorAll('input')).map(e=>({
                name:e.name,type:e.type,required:e.required,minlength:e.minLength,maxlength:e.maxLength})),
              controls:Array.from(f.elements).map(e=>[e.tagName,e.name,e.id,e.type,e.formNoValidate||false])
            })""")
            fields = {e["name"]: {k:v for k,v in e.items() if k != "name"} for e in schema["fields"]}
            if (schema["id"] != "fixture-form" or schema["method"] != "post"
                    or schema["action"] != submit_url
                    or schema["enctype"] != "application/x-www-form-urlencoded"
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
            with page.expect_response(
                lambda r: r.url == submit_url and r.request.method == "POST"
                and r.request.is_navigation_request(), timeout=timeout
            ) as pending:
                button.click(timeout=timeout)
            response = pending.value
            check()
            if posts != 1 or response.status not in (200, 400, 409, 500) or errors:
                raise RuntimeError("Unverified form submission")
            emit("form_submitted", url=submit_url, http_status=response.status, attempt=attempt)
            return selected, response.status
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
            _, status = execute(index, plan[index], attempt)
            result["observations"].append(status)
        return

    suite = {"contract": FORM_SCOPE, "cases": []}
    report["form_suite"] = suite
    for index in range(len(generate_cases(FIELDS))):
        case, observed = execute(index)
        result = {"id": case["id"], "expected": case["expected"], "observed": observed,
                  "replays": [], "classification": "suspected"}
        suite["cases"].append(result)
        if observed != case["expected"]:
            for attempt in (1, 2):
                _, status = execute(index, case, attempt)
                result["replays"].append(status)
        result["classification"] = classification(case["expected"], observed, result["replays"])
        if result["classification"] == "confirmed":
            emit("form_finding_confirmed", url=submit_url, http_status=observed)
