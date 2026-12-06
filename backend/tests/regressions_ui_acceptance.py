"""Native controlled fixture regression comparison; no external target."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from playwright.sync_api import expect, sync_playwright


def test_regressions():
    base=os.environ["QAFORGE_UI_TEST_URL"]
    token=os.environ["QAFORGE_API_TOKEN"]
    assert base=="http://api:8000"
    def request(path,method="GET",body=None,status=200,auth=True,key=None):
        headers={"Authorization":"Bearer "+token} if auth else {}
        if body is not None:
            headers["Content-Type"]="application/json"
        if key is not None:
            headers["Idempotency-Key"]=str(key)
        try:
            with urlopen(Request(base+"/api/v1"+path,headers=headers,method=method,
                                 data=json.dumps(body).encode() if body is not None else None),timeout=10) as response:
                assert response.status==status
                return json.load(response)
        except HTTPError as error:
            assert error.code==status,error.code
            return None
    pid=next(p["id"] for p in request("/projects")["items"] if p["name"]=="Focused backup fixture")
    other=request("/projects","POST",{"name":"Regression isolation control"},201,key=uuid4())["id"]
    prefix=f"/projects/{pid}/environments/{pid}"
    suite=request(prefix+"/test-suites")["suites"][0]
    root=prefix+"/regressions/"+suite["id"]
    state=request(root)
    runs={r["build_ref"]:r for r in state["runs"]}
    before,after,partial=(runs[key] for key in ("build-1","build-2","build-3"))
    assert state["baseline"] is None
    request(root,status=401,auth=False)
    request(f"/projects/{other}/environments/{other}/regressions/"+suite["id"],status=404)
    request(root+"/baseline/"+partial["id"],"PUT",status=409)
    request(root+"/compare/"+after["id"],status=404)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        try:
            context=browser.new_context(service_workers="block")
            external=[]
            def restrict(route):
                if route.request.url.startswith(base+"/"):
                    route.continue_()
                else:
                    external.append(route.request.url)
                    route.abort()
            context.route("**/*",restrict)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(base,wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button",name="Connect",exact=True).click()
            page.get_by_label("Project",exact=True).select_option(pid)
            menu=page.get_by_role("navigation",name="Main navigation")
            expect(menu.get_by_role("button")).to_have_count(11)
            menu.get_by_role("button",name="Regressions",exact=True).click()
            suite_select=page.get_by_role("combobox",name="Regression suite",exact=True)
            expect(suite_select).to_be_visible(timeout=5000)
            expect(suite_select.locator('option[value="'+suite["id"]+'"]')).to_have_count(1,timeout=5000)
            page.get_by_label("Regression suite",exact=True).select_option(suite["id"])
            expect(suite_select).to_have_value(suite["id"])
            expect(page.get_by_role("combobox",name="Baseline run",exact=True)).to_be_visible(timeout=5000)
            page.get_by_label("Baseline run",exact=True).select_option(before["id"])
            page.get_by_role("button",name="Save immutable baseline",exact=True).click()
            expect(page.get_by_test_id("regression-baseline")).to_contain_text("build-1")
            baseline=request(root+"/baseline/"+before["id"],"PUT")
            assert baseline["run_id"]==before["id"]
            request(root+"/baseline/"+after["id"],"PUT",status=409)
            request(root+"/compare/"+before["id"],status=409)
            request(root+"/compare/"+str(uuid4()),status=404)
            expect(page.get_by_role("combobox",name="Candidate run",exact=True)).to_be_visible(timeout=5000)
            page.get_by_label("Candidate run",exact=True).select_option(after["id"])
            expect(page.get_by_test_id("regression-new")).to_have_text("2")
            result=request(root+"/compare/"+after["id"])
            assert result["complete"] and result["counts"]["newly_reproduced"]==2
            assert result["build_identity"]=="operator_label"
            assert {i["candidate_job_id"] for i in result["items"]}=={i["job_id"] for i in after["items"]}
            page.get_by_label("Candidate run",exact=True).select_option(partial["id"])
            expect(page.get_by_test_id("regression-incomparable")).to_have_text("2")
            assert not request(root+"/compare/"+partial["id"])["complete"]
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(page.get_by_test_id("regression-comparison")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width":1440,"height":900})
            page.get_by_label("Project",exact=True).select_option(other)
            expect(page.get_by_test_id("regressions").get_by_text("No saved suites.")).to_be_visible()
            expect(page.get_by_test_id("regression-comparison")).to_have_count(0)
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
