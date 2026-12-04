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
            limited = next(j for j in get("/jobs?project_id=00000000-0000-4000-8000-000000000001")["items"]
                           if j["failure_code"] == "budget_exhausted" and j["max_states"] == 1)
            assert limited["frontier"]["states_observed"] == 1
            page.locator('[data-job-id="'+limited["id"]+'"]').click()
            panel = page.get_by_test_id("exploration-frontier")
            expect(panel).to_contain_text("Pending work")
            expect(panel.get_by_test_id("frontier-pending")).to_have_text("3")
            expect(panel).to_contain_text("/broken")
            expect(panel).to_contain_text("Incomplete execution")
            page.get_by_label("Project", exact=True).select_option(project["id"])
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Projects").click()
            expect(page.get_by_test_id("project-scope")).to_contain_text("Authorized stateless POST: /form-submit")
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Test runs").click()
            for job, count, summary in [(defective, "3", "6 cases · 5 passed · 1 confirmed defects"),
                                        (clean, "0", "6 cases · 6 passed · 0 confirmed defects")]:
                page.locator('[data-job-id="'+job["id"]+'"]').click()
                feed = page.get_by_test_id("robot-activity")
                expect(feed).to_contain_text("Form response observed")
                expected_http = "HTTP 500" if job["mode"]=="defective" else "HTTP 409"
                node = feed.get_by_test_id("trace-node").filter(has_text="Form submission").filter(has_text=expected_http).first
                node.click()
                expect(page.get_by_test_id("trace-output")).to_contain_text(expected_http)
                expect(page.get_by_test_id("trace-output")).to_contain_text("http://qaforge-demo.invalid/form-submit")
                page.get_by_role("button", name="Findings & tests", exact=True).click()
                expect(page.get_by_test_id("finding-count")).to_have_text(count)
                expect(page.get_by_test_id("form-summary")).to_contain_text(summary)
                expect(page.get_by_test_id("form-suite").get_by_role("row").filter(has_text="conflict")).to_contain_text("409")
            page.locator('[data-job-id="'+defective["id"]+'"]').click()
            page.get_by_role("button", name="Findings & tests", exact=True).click()
            import hashlib

            suite = get("/runs/"+defective["id"]+"/forms")["suite"]
            case = next(c for c in suite["cases"] if c["id"] == "at-min")
            assert len(case["evidence"]) == 1 and case["evidence_omission"] is None
            evidence = case["evidence"][0]
            assert evidence["replay"] == 2
            digest = evidence["sha256"]
            evidence_url = base+"/api/v1/runs/"+defective["id"]+"/evidence/"+digest
            with urlopen(Request(evidence_url, headers=headers), timeout=10) as response:
                assert response.headers["Content-Type"] == "image/png"
                assert response.headers["Cache-Control"] == "no-store"
                png = response.read()
            assert png.startswith(bytes.fromhex("89504e470d0a1a0a"))
            assert len(png) == evidence["bytes"]
            assert hashlib.sha256(png).hexdigest() == digest
            with pytest.raises(HTTPError) as denied_image:
                urlopen(evidence_url, timeout=10)
            assert denied_image.value.code == 401
            with pytest.raises(HTTPError) as wrong_run:
                urlopen(Request(base+"/api/v1/runs/"+clean["id"]+"/evidence/"+digest,
                                headers=headers), timeout=10)
            assert wrong_run.value.code == 404
            assert all(not c.get("evidence") for c in get("/runs/"+clean["id"]+"/forms")["suite"]["cases"])
            page.get_by_text("Form evidence", exact=True).click()
            preview = page.get_by_test_id("form-evidence")
            image = preview.get_by_test_id("evidence-image")
            expect(image).to_be_visible()
            expect(image).to_have_js_property("complete", True)
            assert image.evaluate("(img) => img.naturalWidth > 0")
            with page.expect_download() as downloaded_png:
                preview.get_by_role("link", name="Download PNG").click()
            assert downloaded_png.value.path().read_bytes() == png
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
            from uuid import uuid4

            def post(path, body, key=None, authenticated=True):
                h = {"Content-Type": "application/json", "Idempotency-Key": key or str(uuid4())}
                if authenticated:
                    h.update(headers)
                with urlopen(Request(base+"/api/v1"+path, headers=h, data=json.dumps(body).encode(),
                                     method="POST"), timeout=10) as r:
                    return json.load(r)

            replay_jobs = [j for j in jobs if j["source_state_id"] == "form:at-min"
                           and j["status"] == "completed"]
            assert len(replay_jobs) == 2
            for j in replay_jobs:
                page.locator('[data-job-id="'+j["id"]+'"]').click()
                page.get_by_role("button", name="Replay result", exact=True).click()
                expected = "reproduced" if j["mode"] == "defective" else "not_observed"
                expect(page.get_by_test_id("replay-outcome")).to_have_text(expected)
                expect(page.get_by_test_id("form-replay-case")).to_contain_text("Expected HTTP 200")
                expect(page.get_by_test_id("form-replay-case")).to_contain_text("Original HTTP 500")
            route = "/runs/"+defective["id"]+"/forms/at-min/replay"
            for path, body, auth, code in [
                (route, {"mode":"clean"}, False, 401),
                (route, {"mode":"clean","url":"https://outside.invalid"}, True, 422),
                (route, {"mode":"clean","project_id":"00000000-0000-4000-8000-000000000001"}, True, 404),
                ("/runs/"+clean["id"]+"/forms/at-min/replay", {"mode":"clean"}, True, 404),
                ("/runs/"+defective["id"]+"/forms/conflict/replay", {"mode":"clean"}, True, 404),
                ("/runs/"+defective["id"]+"/findings/form:at-min/replay", {"mode":"clean"}, True, 404),
            ]:
                with pytest.raises(HTTPError) as rejected:
                    post(path, body, authenticated=auth)
                assert rejected.value.code == code
            page.locator('[data-job-id="'+defective["id"]+'"]').click()
            page.get_by_role("button", name="Findings & tests", exact=True).click()
            page.get_by_label("Replay form fixture", exact=True).select_option("clean")
            page.get_by_role("button", name="Replay form finding", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("queued")
            page.get_by_role("button", name="Cancel job", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled")
            live_cancelled = next(j for j in get("/jobs?project_id="+project["id"])["items"]
                                  if j["status"] == "cancelled" and not j["source_run_id"])
            page.locator('[data-job-id="'+live_cancelled["id"]+'"]').click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled")
            expect(page.get_by_test_id("cancelled-notice")).to_contain_text("No completed report is available.")
            expect(page.get_by_test_id("events").get_by_test_id("lifecycle-node")).to_have_count(4)
            expect(page.get_by_test_id("robot-activity")).to_contain_text("Form response observed")
            assert not errors, errors
            context.close()
        finally:
            browser.close()
