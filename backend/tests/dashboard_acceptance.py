"""Real browser acceptance of the local dashboard; separate from engine tests."""
import json
import os
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright, expect


def test_dashboard():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000", "Only the isolated Compose control plane is supported"
    request = Request(base + "/api/v1/jobs", headers={"Authorization": "Bearer " + token})
    with urlopen(request, timeout=10) as response:
        jobs = json.load(response)["items"]
    completed = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "defective")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block", accept_downloads=False)
            context.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(base + "/") else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill("invalid")
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(page.get_by_role("alert")).to_contain_text("401")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(page.get_by_role("heading", name="Execution control")).to_be_visible()
            page.locator('[data-job-id="' + completed["id"] + '"]').click()
            expect(page.get_by_test_id("job-status")).to_have_text("completed")
            expect(page.get_by_test_id("state-count")).to_have_text("4")
            expect(page.get_by_test_id("finding-count")).to_have_text("2")
            expect(page.get_by_test_id("events")).to_contain_text("report_committed")
            page.get_by_label("Fixture mode").select_option("clean")
            page.get_by_role("button", name="Start job", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("queued")
            page.get_by_role("button", name="Cancel job", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled", timeout=10000)
            expect(page.get_by_test_id("events")).to_contain_text("cancelled_before_claim")
            page.reload(wait_until="networkidle")
            expect(page.get_by_label("Operator token")).to_be_visible()
            assert not page.evaluate("localStorage.length || sessionStorage.length")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled")
            expect(page.get_by_test_id("events")).to_contain_text("cancelled_before_claim")
            assert not errors, errors
            context.close()
        finally:
            browser.close()
