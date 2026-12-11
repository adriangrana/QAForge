"""Bounded real-browser authentication, protected read and reset experiment."""
import json
import sys
import time
from uuid import UUID

from playwright.sync_api import sync_playwright

from .auth_fixture import ACCOUNT, IDENTITY, LOGIN, MARK, MARK_BODY, SESSION, auth_fixture
from .browser_policy import NavigationGate
from .auth_plan import AuthPlan, MAX_BYTES, decode_auth_plan


def run_auth_fixture(*, executable=None, allow_unsandboxed_fixture=False, plan=None):
    """Only the fixed local fixture; no configurable URLs or credentials.

    No storage_state, traces, screenshots, raw headers, or raw exception text.
    The caller must enforce OS isolation (native gate uses network none).
    """
    if plan is not None and type(plan) is not AuthPlan:
        raise ValueError("Verified authentication plan required")
    if plan is not None and (executable is not None or allow_unsandboxed_fixture):
        raise ValueError("Scoped authentication requires the isolated sandboxed browser")
    if plan is not None:
        from .target_runtime import require_isolated_browser
        require_isolated_browser()
    profile = plan.profile if plan is not None else "legacy"
    mutate = profile != "reader"
    expected_requests = plan.requests if plan is not None else 10
    request_limit = expected_requests if plan is not None else 12
    deadline = time.monotonic() + (plan.seconds if plan is not None else 30)
    report = {"requests": 0, "denials": []}

    def timeout():
        remaining = int((deadline - time.monotonic()) * 1000)
        if remaining <= 0:
            raise TimeoutError("Fixture authentication deadline exceeded")
        return min(5000, remaining)

    def require(condition):
        if not condition:
            raise RuntimeError("Unexpected fixture authentication outcome")

    try:
        with auth_fixture(profile=profile, max_requests=request_limit) as (proxy, state, audit), sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=executable,
                chromium_sandbox=not allow_unsandboxed_fixture, timeout=timeout(),
                proxy={"server": proxy, "bypass": "<-loopback>"})
            try:
                def journey(*, first):
                    context = browser.new_context(java_script_enabled=False, service_workers="block", accept_downloads=False)
                    try:
                        page = context.new_page()
                        gate = NavigationGate(page, report, request_limit)

                        def permitted(request):
                            if request.method == "GET":
                                return request.url in (LOGIN, ACCOUNT) and not request.post_data_buffer
                            expected = state.login_body() if request.url == SESSION else MARK_BODY if request.url == MARK and mutate else None
                            return (request.method == "POST" and expected is not None
                                    and request.headers.get("content-type") == "application/x-www-form-urlencoded"
                                    and request.post_data_buffer == expected)

                        context.route("**/*", lambda route: gate.route(route, allowed_request=permitted))
                        context.route_web_socket("**/*", gate.websocket)

                        def visit(url, status):
                            gate.arm(url)
                            response = page.goto(url, wait_until="load", timeout=timeout())
                            gate.verify(url)
                            require(response is not None and response.status == status)

                        def submit(form, url):
                            require(form.count() == 1 and form.get_attribute("method") == "post"
                                    and form.get_attribute("action") == "/" + url.rsplit("/", 1)[-1])
                            button = form.locator('button[type="submit"]')
                            require(button.count() == 1)
                            gate.arm(url, "POST")
                            with page.expect_response(lambda r: r.url == url and r.request.method == "POST",
                                                      timeout=timeout()) as pending:
                                button.click(timeout=timeout())
                            page.wait_for_load_state("load", timeout=timeout())
                            gate.verify(url)
                            require(pending.value.status == 200)

                        if first:
                            visit(ACCOUNT, 401)
                        visit(LOGIN, 200)
                        form = page.locator("form#login")
                        require(form.count() == 1 and form.locator("input").count() == 2)
                        username, password = state.credentials()
                        form.locator('input[name="username"]').fill(username, timeout=timeout())
                        form.locator('input[name="password"][type="password"]').fill(password, timeout=timeout())
                        submit(form, SESSION)
                        visit(ACCOUNT, 200)
                        require(page.locator("#state").inner_text(timeout=timeout()) == "initial")
                        if not mutate:
                            require(page.locator("form#mark").count() == 0)
                        if first:
                            if mutate:
                                submit(page.locator("form#mark"), MARK)
                                visit(ACCOUNT, 200)
                                require(page.locator("#state").inner_text(timeout=timeout()) == "checked")
                            state.reset()
                            visit(ACCOUNT, 401)  # Existing context still holds the old cookie.
                        gate.finish()
                    finally:
                        context.close()

                journey(first=True)
                journey(first=False)
                require(report["requests"] == audit["accepted"] == expected_requests and not report["denials"]
                        and not any(audit.get(k, 0) for k in ("denied", "budget_denied", "rate_denied",
                                                             "connection_denied", "transport_failed")))
            finally:
                browser.close()
        timeout()
        result = {"schema": "qaforge-auth-fixture-v1", "identity": state.identity,
                "status": "completed", "requests": report["requests"],
                "unauthenticated_denied": True, "authenticated_read": True,
                "controlled_mutation": mutate, "stale_session_denied": True,
                "seed_restored": True, "external_execution": False}
        if plan is not None:
            result.update(project_id=str(plan.project_id), environment_id=str(plan.environment_id),
                          identity_ref=plan.identity_ref, plan_sha256=plan.digest)
        return result
    except Exception:
        # Playwright exceptions can include submitted values. Never expose them.
        raise RuntimeError("Controlled authentication fixture failed") from None

def main():
    try:
        role, digest, project, environment = sys.argv[1:]
        if role != "scoped":
            raise ValueError("Unsupported authentication operation")
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        plan = decode_auth_plan(raw, digest, UUID(project), UUID(environment))
        print(json.dumps(run_auth_fixture(plan=plan), sort_keys=True, separators=(",", ":")))
    except Exception:
        print("Scoped authentication execution denied or failed", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
