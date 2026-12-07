"""Native API and Chromium suite acceptance with real saved cases."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_suite_workspace():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"

    def request(path, method="GET", body=None, status=200, key=None, auth=True):
        headers = {"Authorization": "Bearer " + token} if auth else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if key is not None:
            headers["Idempotency-Key"] = str(key)
        try:
            with urlopen(Request(base+"/api/v1"+path, headers=headers, method=method,
                                 data=json.dumps(body).encode() if body is not None else None), timeout=10) as response:
                assert response.status == status
                return json.load(response)
        except HTTPError as error:
            assert error.code == status, error.code
            return None

    pid = next(p["id"] for p in request("/projects")["items"] if p["name"] == "Focused backup fixture")
    other = request("/projects", "POST", {"name":"Suite isolation control"}, 201, key=uuid4())["id"]
    root = f"/projects/{pid}/environments/{pid}"
    other_root = f"/projects/{other}/environments/{other}"
    library = root+"/test-library"
    candidates = request(library)["candidates"]
    saved = [request(library+"/sources/"+c["source_run_id"]+"/"+c["source_ref"],"PUT")
             for c in (next(c for c in candidates if c["kind"]=="navigation"),next(c for c in candidates if c["kind"]=="form"))]
    ids = [t["id"] for t in saved]
    suites = root+"/test-suites"
    request(suites,status=401,auth=False)
    request(suites,"POST",{"name":"duplicate","test_ids":[ids[0],ids[0]]},422,key=uuid4())
    request(other_root+"/test-suites","POST",{"name":"foreign","test_ids":ids},404,key=uuid4())

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block")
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
            menu.get_by_role("button", name="Test suites", exact=True).click()
            panel = page.get_by_test_id("test-suites")
            expect(page.get_by_label("Suite name")).to_have_count(0)
            panel.get_by_role("button", name="+ New suite", exact=True).click()
            page.get_by_label("Suite name").fill("Discarded suite")
            panel.get_by_role("checkbox").first.check()
            panel.get_by_role("button", name="Cancel", exact=True).click()
            expect(page.get_by_label("Suite name")).to_have_count(0)
            assert not request(suites)["suites"]
            panel.get_by_role("button", name="+ New suite", exact=True).click()
            expect(page.get_by_label("Suite name")).to_have_value("")
            expect(panel.get_by_role("checkbox").first).not_to_be_checked()
            page.get_by_label("Suite name").fill("Smoke suite")
            expect(panel.get_by_role("checkbox")).to_have_count(2)
            # Select by label in stable order, not creation timestamp.
            for test in saved:
                panel.get_by_role("checkbox", name=test["label"]+" · "+test["kind"]).check()
            panel.get_by_role("button", name="Save suite", exact=True).click()
            expect(panel.get_by_role("heading", name="Smoke suite")).to_be_visible()
            expect(page.get_by_label("Suite name")).to_have_count(0)
            suite = request(suites)["suites"][0]
            assert [m["test_id"] for m in suite["members"]] == ids
            assert request(suites,"POST",{"name":"Smoke suite","test_ids":ids},201,key=suite["id"]) == suite
            request(suites,"POST",{"name":"Smoke suite","test_ids":list(reversed(ids))},409,key=suite["id"])
            request(other_root+"/test-suites/"+suite["id"]+"/runs","POST",{"mode":"clean"},404,key=uuid4())
            # Fill the global queue with 19 harmless unclaimed jobs; only one
            # slot remains. A two-member group must roll back even its first insert.
            filler=[]
            try:
                for _ in range(19):
                    filler.append(request("/jobs","POST",{"mode":"clean","project_id":pid,"environment_id":pid},202,key=uuid4())["id"])
                before = request("/jobs?limit=100")["items"]
                request(suites+"/"+suite["id"]+"/runs","POST",{"mode":"clean"},409,key=uuid4())
                assert request("/jobs?limit=100")["items"] == before
                assert not request(suites)["runs"]
            finally:
                for job_id in filler:
                    assert request("/jobs/"+job_id+"/cancel","POST")["status"]=="cancelled"
            panel.get_by_role("button", name="Run suite", exact=True).click()
            expect(panel.get_by_test_id("suite-outcome")).to_contain_text("queued")
            state=request(suites)
            assert len(state["runs"])==1
            run=state["runs"][0]
            retry=request(suites+"/"+suite["id"]+"/runs","POST",{"mode":"clean"},202,key=run["id"])
            assert retry==run
            request(suites+"/"+suite["id"]+"/runs","POST",{"mode":"defective"},409,key=run["id"])
            assert [i["test_id"] for i in run["items"]]==ids
            assert all(i["status"]=="queued" for i in run["items"])
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(panel).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width":1440,"height":900})
            page.get_by_label("Project",exact=True).select_option(other)
            expect(panel.get_by_text("No saved suites.")).to_be_visible()
            expect(panel.locator("[data-suite-run]")).to_have_count(0)
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
