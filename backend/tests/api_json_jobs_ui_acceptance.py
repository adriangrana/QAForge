"""Native UI and API integration of durable JSON jobs; no external traffic."""
from hashlib import sha256
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


BASE = os.environ.get("QAFORGE_UI_TEST_URL")
TOKEN = os.environ.get("QAFORGE_API_TOKEN")


def request(path, method="GET", body=None, status=200, auth=True, key=None):
    assert BASE == "http://api:8000" and TOKEN
    headers = {"Authorization": "Bearer " + TOKEN} if auth else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if key is not None:
        headers["Idempotency-Key"] = str(key)
    try:
        with urlopen(Request(BASE+"/api/v1"+path, headers=headers, method=method,
                             data=json.dumps(body).encode() if body is not None else None), timeout=10) as response:
            assert response.status == status
            return json.load(response)
    except HTTPError as error:
        assert error.code == status, error.code
        return None


def project_id():
    return next(p["id"] for p in request("/projects")["items"] if p["name"] == "Focused backup fixture")


def workspace(browser, pid):
    context = browser.new_context(service_workers="block")
    external, errors = [], []
    def restrict(route):
        if route.request.url.startswith(BASE+"/"):
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()
    context.route("**/*", restrict)
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="networkidle")
    page.get_by_label("Operator token").fill(TOKEN)
    page.get_by_role("button", name="Connect", exact=True).click()
    page.get_by_label("Project", exact=True).select_option(pid)
    menu=page.get_by_role("navigation", name="Main navigation")
    expect(menu.get_by_role("button")).to_have_count(12)
    menu.get_by_role("button", name="API testing", exact=True).click()
    return page, errors, external


def test_queue_api_jobs():
    pid = project_id()
    root = f"/projects/{pid}/environments/{pid}/api-json-jobs"
    other = request("/projects", "POST", {"name":"API job isolation control", "max_requests":2}, 201, key=uuid4())["id"]
    request(root, status=401, auth=False)
    request(root, "POST", {"mode":"clean","url":"https://example.com"}, 422, key=uuid4())
    request(f"/projects/{other}/environments/{pid}/api-json-jobs", status=404)
    request(f"/projects/{other}/environments/{other}/api-json-jobs", "POST", {"mode":"clean"},409,key=uuid4())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            page, errors, external = workspace(browser, pid)
            panel = page.get_by_test_id("api-json-jobs")
            expect(panel.get_by_text("No JSON jobs yet.")).to_be_visible()
            page.get_by_role("button", name="Queue JSON contract", exact=True).click()
            expect(panel.locator("[data-json-job]")).to_have_count(1)
            page.get_by_role("combobox", name="JSON fixture mode", exact=True).select_option("defective")
            page.get_by_role("button", name="Queue JSON contract", exact=True).click()
            expect(panel.locator("[data-json-job]")).to_have_count(2)
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(panel.get_by_role("table",name="Recent API jobs")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width":1440,"height":900})
            page.get_by_label("Project", exact=True).select_option(other)
            expect(panel.get_by_text("No JSON jobs yet.")).to_be_visible()
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
    key=uuid4()
    body={"mode":"clean"}
    cancelled=request(root,"POST",body,202,key=key)
    assert request(root,"POST",body,202,key=key)==cancelled
    request(root,"POST",{"mode":"defective"},409,key=key)
    request("/jobs","POST",{"mode":"clean","project_id":pid,"environment_id":pid},409,key=key)
    stopped=request("/jobs/"+cancelled["id"]+"/cancel","POST")
    assert stopped["status"]=="cancelled" and stopped["api_result"] is None
    assert len(request(root)["items"])==3


def test_persisted_api_jobs():
    pid=project_id()
    root=f"/projects/{pid}/environments/{pid}/api-json-jobs"
    jobs=request(root)["items"]
    assert len(jobs)==3
    for job in jobs:
        assert job["job_kind"]=="api_json"
        if job["status"]=="cancelled":
            assert job["api_result"] is job["api_result_sha256"] is None
            continue
        assert job["status"]=="completed"
        result=job["api_result"]
        assert result["contract_sha256"]==job["api_contract_sha256"]
        encoded=json.dumps(result,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
        assert sha256(encoded).hexdigest()==job["api_result_sha256"]
        assert request("/runs/"+job["id"],status=404) is None
        assert request("/jobs/"+job["id"]+"/activity")["items"]==[]
        assert request("/jobs/"+job["id"]+"/events")["items"][-1]["reason"]=="api_contract_committed"
    defective=next(j for j in jobs if j["mode"]=="defective")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        try:
            page,errors,external=workspace(browser,pid)
            panel=page.get_by_test_id("api-json-jobs")
            panel.locator('[data-json-job="'+defective["id"]+'"]').get_by_role("button",name="Open API job").click()
            page.get_by_role("navigation",name="Run details").get_by_role("button",name="JSON contract result",exact=True).click()
            result=page.get_by_test_id("api-json-result")
            expect(result.get_by_test_id("json-mismatches")).to_have_text("3")
            expect(result.get_by_role("row").filter(has_text="/api/version")).to_contain_text("503")
            expect(page.get_by_role("button",name="Findings & tests",exact=True)).to_have_count(0)
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(result).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
