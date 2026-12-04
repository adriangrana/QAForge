"""Real dashboard acceptance after the scoped form jobs have been dispatched."""
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest
from playwright.sync_api import sync_playwright, expect


def test_forms_dashboard():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    assert base == "http://api:8000"
    token = os.environ["QAFORGE_API_TOKEN"]
    headers = {"Authorization":"Bearer "+token}

    def get(path):
        with urlopen(Request(base+"/api/v1"+path, headers=headers), timeout=10) as r:
            return json.load(r)

    project = next(p for p in get("/projects")["items"] if p["name"] == "Form contract workspace")
    jobs = get("/jobs?project_id="+project["id"])["items"]
    defective = next(j for j in jobs if j["mode"]=="defective" and j["status"]=="completed" and not j["source_run_id"])
    clean = next(j for j in jobs if j["mode"]=="clean" and j["status"]=="completed" and not j["source_run_id"])
    with pytest.raises(HTTPError) as denied:
        urlopen(base+"/api/v1/runs/"+defective["id"]+"/forms", timeout=10)
    assert denied.value.code == 401
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block")
            context.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(base+"/") else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            page.get_by_label("Project", exact=True).select_option(project["id"])
            expect(page.get_by_test_id("project-scope")).to_contain_text("Authorized stateless POST: /form-submit")
            for job, count, summary in [(defective, "3", "6 cases · 5 passed · 1 confirmed defects"),
                                        (clean, "0", "6 cases · 6 passed · 0 confirmed defects")]:
                page.locator('[data-job-id="'+job["id"]+'"]').click()
                expect(page.get_by_test_id("finding-count")).to_have_text(count)
                expect(page.get_by_test_id("form-summary")).to_contain_text(summary)
                expect(page.get_by_test_id("form-suite").get_by_role("row").filter(has_text="conflict")).to_contain_text("409")
                expect(page.get_by_test_id("robot-activity")).to_contain_text("Form response observed")
            page.locator('[data-job-id="'+defective["id"]+'"]').click()
            button = page.get_by_role("button", name="Export form Playwright test", exact=True)
            expect(button).to_have_count(1)
            with page.expect_download() as downloaded:
                button.click()
            assert downloaded.value.suggested_filename == "qaforge-form-at-min.spec.ts"
            from qaforge.form_export import export_form_regression
            worker = get("/runs/"+defective["id"])["report"]["worker"]
            assert downloaded.value.path().read_text(encoding="utf-8") == export_form_regression(worker, "at-min")
            for run_id, case_id in [(clean["id"], "at-min"), (defective["id"], "conflict"), (defective["id"], "unknown")]:
                with pytest.raises(HTTPError) as rejected:
                    get("/runs/"+run_id+"/forms/"+case_id+"/regression")
                assert rejected.value.code == 404
            with pytest.raises(HTTPError) as denied_export:
                urlopen(base+"/api/v1/runs/"+defective["id"]+"/forms/at-min/regression", timeout=10)
            assert denied_export.value.code == 401
            assert not errors, errors
            context.close()
        finally:
            browser.close()
