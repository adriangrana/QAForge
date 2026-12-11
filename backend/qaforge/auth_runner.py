"""Bounded real-browser authentication, protected read and reset experiment."""
import time

from playwright.sync_api import sync_playwright

from .auth_fixture import ACCOUNT, IDENTITY, LOGIN, MARK, MARK_BODY, SESSION, auth_fixture
from .browser_policy import NavigationGate


def run_auth_fixture(*, executable=None, allow_unsandboxed_fixture=False):
    """Only the fixed local fixture; no configurable URLs or credentials.

    No storage_state, traces, screenshots, raw headers, or raw exception text.
    The caller must enforce OS isolation (native gate uses network none).
    """
    deadline = time.monotonic() + 30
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
        with auth_fixture() as (proxy, state, audit), sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=executable,
                chromium_sandbox=not allow_unsandboxed_fixture, timeout=10000,
                proxy={"server": proxy, "bypass": "<-loopback>"})
            try:
                def journey(*, first):
                    context = browser.new_context(java_script_enabled=False, service_workers="block", accept_downloads=False)
                    try:
                        page = context.new_page()
                        gate = NavigationGate(page, report, 12)

                        def permitted(request):
                            if request.method == "GET":
                                return request.url in (LOGIN, ACCOUNT) and not request.post_data_buffer
                            expected = state.login_body() if request.url == SESSION else MARK_BODY if request.url == MARK else None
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
                        if first:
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
                require(report["requests"] == audit["accepted"] == 10 and not report["denials"]
                        and not any(audit.get(k, 0) for k in ("denied", "budget_denied", "rate_denied",
                                                             "connection_denied", "transport_failed")))
            finally:
                browser.close()
        return {"schema": "qaforge-auth-fixture-v1", "identity": IDENTITY,
                "status": "completed", "requests": report["requests"],
                "unauthenticated_denied": True, "authenticated_read": True,
                "controlled_mutation": True, "stale_session_denied": True,
                "seed_restored": True, "external_execution": False}
    except Exception:
        # Playwright exceptions can include submitted values. Never expose them.
        raise RuntimeError("Controlled authentication fixture failed") from None
