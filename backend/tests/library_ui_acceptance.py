"""Native API/Chromium acceptance with a real persisted fixture run; no external I/O."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_library_workspace():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"

    def request(path, method="GET", body=None, status=200, auth=True, key=None, raw=False):
        headers = {"Authorization": "Bearer " + token} if auth else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if key is not None:
            headers["Idempotency-Key"] = str(key)
        try:
            with urlopen(Request(base+"/api/v1"+path, headers=headers, method=method,
                                 data=json.dumps(body).encode() if body is not None else None), timeout=10) as response:
                assert response.status == status
                return response.read() if raw else json.load(response)
        except HTTPError as error:
            assert error.code == status, error.code
            return None

    project = next(p for p in request("/projects")["items"] if p["name"] == "Focused backup fixture")
    pid = project["id"]
    other = request("/projects", "POST", {"name":"Library isolation control"}, 201, key=uuid4())["id"]
    root = f"/projects/{pid}/environments/{pid}/test-library"
    other_root = f"/projects/{other}/environments/{other}/test-library"
    initial = request(root)
    assert len(initial["candidates"]) == 3 and not initial["items"]
    assert not request(other_root)["candidates"]
    request(root, status=401, auth=False)
    nav = next(c for c in initial["candidates"] if c["kind"] == "navigation")
    form = next(c for c in initial["candidates"] if c["kind"] == "form")
    source_path = "/sources/" + nav["source_run_id"] + "/" + nav["source_ref"]
    request(other_root+source_path, "PUT", status=404)
    request(root+"/sources/"+nav["source_run_id"]+"/form:at-max-invalid", "PUT", status=422)
    saved = request(root+source_path, "PUT")
    assert request(root+source_path, "PUT") == saved
    assert saved["plan_sha256"] == nav["plan_sha256"] and saved["source_report_sha256"] == nav["source_report_sha256"]
    request(other_root+"/"+saved["id"]+"/regression", status=404)
    request(other_root+"/"+saved["id"]+"/replay", "POST", {"mode":"clean"}, 404, key=uuid4())
    request(root+"/"+saved["id"]+"/replay", "POST", {"mode":"clean", "environment_id":other}, 422, key=uuid4())
    assert request(root+"/"+saved["id"]+"/regression", raw=True) == request(
        "/runs/"+nav["source_run_id"]+"/findings/"+nav["source_ref"]+"/regression", raw=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block", accept_downloads=True)
            external = []
            def restrict(route):
                if route.request.url.startswith(base+"/"):
                    route.continue_()
                else:
                    external.append(route.request.url)
                    route.abort()
            context.route("**/*", restrict)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            page.get_by_label("Project", exact=True).select_option(pid)
            menu = page.get_by_role("navigation", name="Main navigation")
            expect(menu.get_by_role("button")).to_have_count(12)
            menu.get_by_role("button", name="Test library", exact=True).click()
            library = page.get_by_test_id("test-library")
            expect(library.locator("[data-saved-test]")).to_have_count(1)
            library.locator('[data-source-ref="'+form["source_ref"]+'"]').get_by_role("button", name="Save test", exact=True).click()
            expect(library.locator("[data-saved-test]")).to_have_count(2)
            form_row = library.locator("[data-saved-test]").filter(has_text="Form: "+form["source_ref"][5:])
            with page.expect_download() as downloaded:
                form_row.get_by_role("button", name="Export Playwright test", exact=True).click()
            assert downloaded.value.path().read_bytes() == request(
                "/runs/"+form["source_run_id"]+"/forms/"+form["source_ref"][5:]+"/regression", raw=True)
            library.get_by_role("button", name="Refresh library").click()
            expect(library.locator("[data-saved-test]")).to_have_count(2)
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(library).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width":1440,"height":900})
            page.get_by_label("Environment", exact=True).select_option("all")
            expect(page.get_by_role("heading", name="Select a specific environment")).to_be_visible()
            page.get_by_label("Environment", exact=True).select_option(pid)
            expect(library.locator("[data-saved-test]")).to_have_count(2)
            page.get_by_label("Project", exact=True).select_option(other)
            expect(library.get_by_text("No matching saved tests.")).to_be_visible()
            expect(library.locator("[data-saved-test]")).to_have_count(0)
            assert not errors and not external, (errors,external)
        finally:
            browser.close()
