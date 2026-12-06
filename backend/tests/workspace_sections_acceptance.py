"""Real Chromium coverage for project intelligence and execution-specific workspaces."""
import json
import os
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_workspace_sections():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + token}

    def get(path):
        with urlopen(Request(base + "/api/v1" + path, headers=headers), timeout=10) as response:
            return json.load(response)

    projects = get("/projects")["items"]
    project = next(p for p in projects if p["scope_version"] == "http-demo-form-v1"
                   and p["name"] in ("Form contract workspace", "Focused backup fixture"))
    reports = get("/runs?project_id=" + project["id"])["items"]
    defective = next(r for r in reports if r["defective"] and r["form_finding_count"] == 1)
    clean = next(r for r in reports if not r["defective"])
    detail = get("/runs/" + defective["id"])
    payload = json.dumps({"name": "Empty sidebar " + uuid4().hex[:8],
                          "max_actions": 12}).encode()
    with urlopen(Request(base + "/api/v1/projects", data=payload, method="POST",
                         headers={**headers, "Content-Type": "application/json",
                                  "Idempotency-Key": str(uuid4())}), timeout=10) as response:
        empty = json.load(response)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block", accept_downloads=True)
            context.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(base + "/") else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            nav = page.get_by_role("navigation", name="Main navigation")
            expect(nav.get_by_role("button")).to_have_count(12)
            page.get_by_label("Project", exact=True).select_option(project["id"])
            nav.get_by_role("button", name="State explorer", exact=True).click()
            expect(page.get_by_role("heading", name="State explorer", exact=True)).to_be_visible()
            expect(page.get_by_test_id("aggregate-finding-count")).to_have_text("3")
            expect(page.get_by_test_id("aggregate-state-count")).to_have_text("5")
            expect(page.get_by_test_id("aggregate-transition-count")).to_have_text("8")
            expect(page.get_by_label("Source report", exact=True)).to_have_count(0)
            page.get_by_role("button", name="Inspect Product details", exact=True).click()
            expect(page.get_by_test_id("aggregate-state-detail")).to_contain_text("In-page state")
            expect(page.get_by_test_id("aggregate-state-detail").locator('[data-source-run="' + defective["id"] + '"]')).to_be_visible()
            expect(page.get_by_test_id("aggregate-state-detail").locator('[data-source-run="' + clean["id"] + '"]')).to_be_visible()
            nav.get_by_role("button", name="Findings", exact=True).click()
            expect(page.get_by_test_id("finding-group")).to_have_count(3)
            group = page.get_by_test_id("finding-group").filter(has_text="Form contract violation")
            expect(group).to_have_count(1)
            group.locator("summary").click()
            group.locator('[data-source-run="' + defective["id"] + '"]').click()
            expect(page.get_by_test_id("job-status")).to_have_text("completed")
            tabs = page.get_by_role("navigation", name="Run details")
            tabs.get_by_role("button", name="State explorer", exact=True).click()
            expect(page.get_by_test_id("state-count")).to_have_text("5")
            page.get_by_role("button", name="Inspect Product details", exact=True).click()
            expect(page.get_by_test_id("semantic-state-detail")).to_be_visible()
            tabs.get_by_role("button", name="Findings & tests", exact=True).click()
            expect(page.get_by_test_id("finding-count")).to_have_text("3")
            expect(page.get_by_test_id("form-summary")).to_contain_text("1 confirmed defects")
            expect(page.get_by_role("button", name="Replay form finding", exact=True)).to_be_visible()
            page.locator('[data-job-id="' + clean["id"] + '"]').click()
            tabs.get_by_role("button", name="Findings & tests", exact=True).click()
            expect(page.get_by_test_id("finding-count")).to_have_text("0")
            expect(page.get_by_test_id("form-summary")).to_contain_text("6 passed")
            nav.get_by_role("button", name="Reports", exact=True).click()
            source = page.get_by_label("Source report", exact=True)
            source.select_option(defective["id"])
            expect(source).to_have_value(defective["id"])
            with page.expect_download() as downloaded:
                page.get_by_role("button", name="Download JSON report", exact=True).click()
            download = downloaded.value
            assert download.suggested_filename == "qaforge-" + defective["id"] + ".json"
            assert json.loads(download.path().read_bytes()) == detail
            for width in (1440, 1024, 390):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
                expect(source).to_be_visible()
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_role("button", name="Open in Test runs", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("completed")
            expect(page.locator('[data-job-id="' + defective["id"] + '"]')).to_have_class("run-item selected")
            nav.get_by_role("button", name="Reports", exact=True).click()
            page.get_by_label("Project", exact=True).select_option(empty["id"])
            expect(page.get_by_role("heading", name="No completed reports", exact=True)).to_be_visible()
            expect(page.get_by_label("Source report", exact=True)).to_have_count(0)
            expect(page.get_by_role("button", name="Download JSON report", exact=True)).to_have_count(0)
            nav.get_by_role("button", name="Findings", exact=True).click()
            expect(page.get_by_role("heading", name="No completed reports", exact=True)).to_be_visible()
            nav.get_by_role("button", name="State explorer", exact=True).click()
            expect(page.get_by_role("heading", name="No completed reports", exact=True)).to_be_visible()
            nav.get_by_role("button", name="Settings", exact=True).click()
            expect(page.get_by_test_id("project-scope")).to_contain_text("External targets disabled")
            page.get_by_role("button", name="Configure next run", exact=True).click()
            expect(page.get_by_label("Max actions", exact=True)).to_have_value("12")
            nav.get_by_role("button", name="Settings", exact=True).click()
            page.get_by_role("button", name="Disconnect session", exact=True).click()
            expect(page.get_by_label("Operator token")).to_be_visible()
            assert not page.evaluate("localStorage.length || sessionStorage.length")
            assert not errors, errors
        finally:
            browser.close()
