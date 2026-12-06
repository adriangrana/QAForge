"""Compare two genuine, independently executed controlled Chromium reports."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_compare_saved_observations():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + token}

    def get(path, status=200, auth=True):
        try:
            with urlopen(Request(base + "/api/v1" + path, headers=headers if auth else {}), timeout=10) as response:
                assert status == 200 and response.status == status
                return json.load(response)
        except HTTPError as error:
            assert error.code == status, error.code
            return None

    projects = get("/projects")["items"]
    project = next(p for p in projects if p["name"] == "Focused backup fixture")
    other = next(p for p in projects if p["name"] == "Report isolation control")
    pid = project["id"]
    root = "/projects/" + pid + "/environments/" + pid + "/static-reports"
    summaries = get(root)["items"]
    assert len(summaries) == 2
    details = [get(root + "/" + s["session_id"]) for s in summaries]
    before = next(d for d in details if d["report"]["states"][1]["http_status"] == 404)
    after = next(d for d in details if d["report"]["states"][1]["http_status"] == 200)
    query = "/compare?baseline_id=" + before["session_id"] + "&candidate_id=" + after["session_id"]
    result = get(root + query)
    assert result["classification"] == "comparison_only" and result["status_changes"] == 1
    assert result["incomparable_pages"] == result["link_changes"] == 0
    assert result["baseline"]["report_sha256"] == before["report_sha256"]
    assert result["candidate"]["report_sha256"] == after["report_sha256"]
    assert result["pages"][1]["path"] == "/catalog"
    assert result["pages"][1]["status_comparison"] == "status_changed"
    assert result["pages"][1]["baseline"]["http_status"] == 404
    assert result["pages"][1]["candidate"]["http_status"] == 200
    get(root + query, 401, auth=False)
    get(root + "/compare?baseline_id=" + before["session_id"] + "&candidate_id=" + before["session_id"], 409)
    get(root + "/compare?baseline_id=" + before["session_id"] + "&candidate_id=" + str(uuid4()), 404)
    other_root = "/projects/" + other["id"] + "/environments/" + other["id"] + "/static-reports"
    get(other_root + query, 404)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block")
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
            page.get_by_label("Project", exact=True).select_option(pid)
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Reports", exact=True).click()
            page.get_by_role("navigation", name="Report type").get_by_role("button", name="Static observations", exact=True).click()
            page.get_by_label("Observation report", exact=True).select_option(after["session_id"])
            baseline = page.get_by_label("Baseline observation report", exact=True)
            baseline.select_option(before["session_id"])
            comparison = page.get_by_test_id("static-comparison")
            expect(comparison.get_by_test_id("static-status-changes")).to_have_text("1")
            row = comparison.get_by_role("table", name="Observation comparison").get_by_role("row").filter(has_text="/catalog")
            expect(row).to_contain_text("404")
            expect(row).to_contain_text("200")
            expect(row).to_contain_text("HTTP status changed")
            for width in (1440, 1024, 390):
                page.set_viewport_size({"width": width, "height": 900})
                expect(baseline).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_label("Project", exact=True).select_option(other["id"])
            expect(page.get_by_test_id("static-reports-empty")).to_be_visible()
            expect(comparison).to_have_count(0)
            assert not errors and not external, (errors, external)
        finally:
            browser.close()
