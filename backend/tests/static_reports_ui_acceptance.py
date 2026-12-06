"""Real scoped dashboard acceptance against the persisted split-topology report."""
import json
import os
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright


def test_static_reports_workspace():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + token}

    def get(path):
        with urlopen(Request(base + "/api/v1" + path, headers=headers), timeout=10) as response:
            return json.load(response)

    projects = get("/projects")["items"]
    project = next(p for p in projects if p["name"] == "Focused backup fixture")
    other = next(p for p in projects if p["name"] == "Report isolation control")
    pid = project["id"]
    root = "/projects/" + pid + "/environments/" + pid + "/static-reports"
    summaries = get(root)["items"]
    assert len(summaries) == 1
    summary = summaries[0]
    detail = get(root + "/" + summary["session_id"])
    assert summary["origin"] == detail["origin"] == "https://example.com"
    assert detail["source_kind"] == "controlled_fixture"

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block", accept_downloads=True)
            external = []
            def restrict(route):
                if route.request.url.startswith(base + "/"):
                    route.continue_()
                else:
                    external.append(route.request.url)
                    route.abort()
            context.route("**/*", restrict)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            nav = page.get_by_role("navigation", name="Main navigation")
            expect(nav.get_by_role("button")).to_have_count(10)
            page.get_by_label("Project", exact=True).select_option(pid)
            nav.get_by_role("button", name="Reports", exact=True).click()
            types = page.get_by_role("navigation", name="Report type")
            expect(types.get_by_role("button", name="Fixture reports", exact=True)).to_have_attribute("aria-pressed", "true")
            expect(page.get_by_role("heading", name="No completed reports", exact=True)).to_be_visible()
            types.get_by_role("button", name="Static observations", exact=True).click()
            expect(page.get_by_label("Observation report")).to_have_value(summary["session_id"])
            report = page.get_by_test_id("static-report-detail")
            expect(report).to_contain_text("Controlled fixture")
            expect(report).to_contain_text("HTTP statuses are not confirmed defects")
            expect(report.get_by_test_id("static-observed-count")).to_have_text("2")
            expect(report.get_by_role("table", name="Observed pages").get_by_role("row")).to_have_count(3)
            expect(report.get_by_role("table", name="Observed pages").get_by_role("row").filter(has_text="/catalog")).to_contain_text("404")
            expect(report.get_by_role("table", name="Observed links").get_by_role("row")).to_have_count(2)
            expect(report).to_contain_text("Discovered frontier exhausted")
            report.locator("summary").click()
            expect(report.get_by_test_id("static-report-digest")).to_have_text(detail["report_sha256"])
            with page.expect_download() as downloaded:
                report.get_by_role("button", name="Download observations JSON").click()
            assert downloaded.value.suggested_filename == "qaforge-static-" + summary["session_id"] + ".json"
            assert json.loads(downloaded.value.path().read_bytes()) == detail
            for width in (1440, 1024, 390):
                page.set_viewport_size({"width": width, "height": 900})
                expect(page.get_by_label("Observation report")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_role("button", name="Refresh observations").click()
            expect(report.get_by_test_id("static-observed-count")).to_have_text("2")
            environment = page.get_by_label("Environment", exact=True)
            environment.select_option("all")
            expect(page.get_by_role("heading", name="Select a specific environment")).to_be_visible()
            expect(report).to_have_count(0)
            environment.select_option(pid)
            expect(report.get_by_test_id("static-observed-count")).to_have_text("2")
            page.get_by_label("Project", exact=True).select_option(other["id"])
            expect(page.get_by_test_id("static-reports-empty")).to_be_visible()
            expect(report).to_have_count(0)
            page.get_by_label("Project", exact=True).select_option(pid)
            expect(report.get_by_test_id("static-observed-count")).to_have_text("2")
            types.get_by_role("button", name="Fixture reports", exact=True).click()
            expect(page.get_by_role("heading", name="No completed reports", exact=True)).to_be_visible()
            expect(report).to_have_count(0)
            nav.get_by_role("button", name="Findings", exact=True).click()
            expect(page.get_by_role("heading", name="No completed reports", exact=True)).to_be_visible()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
