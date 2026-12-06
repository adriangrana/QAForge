"""Verify status contracts against actual manifest-bound TLS fixture evidence."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_status_contract_workspace():
    base=os.environ["QAFORGE_UI_TEST_URL"]
    token=os.environ["QAFORGE_API_TOKEN"]
    assert base=="http://api:8000"

    def request(path, raw=None, status=200, auth=True, content_type="application/json"):
        headers={"Authorization":"Bearer "+token} if auth else {}
        if raw is not None:
            headers["Content-Type"]=content_type
        try:
            with urlopen(Request(base+"/api/v1"+path, headers=headers, data=raw),timeout=10) as response:
                assert response.status==status
                return json.load(response)
        except HTTPError as error:
            assert error.code==status,error.code
            assert b"private-canary" not in error.read()
            return None

    projects=request("/projects")["items"]
    pid=next(p["id"] for p in projects if p["name"]=="Focused backup fixture")
    other=next(p["id"] for p in projects if p["name"]=="Report isolation control")
    root=f"/projects/{pid}/environments/{pid}/static-reports"
    summaries=request(root)
    assert len(summaries["items"])==1
    report=summaries["items"][0]
    sid=report["session_id"]
    detail=request(root+"/"+sid)
    assert [s["http_status"] for s in detail["report"]["states"]]==[200,404]
    endpoint=root+"/"+sid+"/status-contract"
    spec={"openapi":"3.1.0","servers":[{"url":report["origin"]}],
          "paths":{"/":{"get":{"responses":{"200":{}}}},
                   "/catalog":{"get":{"responses":{"200":{}}},"post":{}},
                   "/private-canary":{"get":{"responses":{"200":{}}}}}}
    raw=json.dumps(spec).encode()
    result=request(endpoint,raw)
    assert result["counts"]=={"declared":1,"undeclared":1,"unverified":0}
    assert result["report_sha256"]==report["report_sha256"] and result["all_eligible_observed"]
    assert result["skipped"]["outside_scope"]==result["skipped"]["non_get"]==1
    assert not result["persisted"] and not result["execution_enabled"]
    assert "private-canary" not in json.dumps(result)
    spec["paths"]["/catalog"]["get"]["responses"]={"404":{}}
    declared=request(endpoint,json.dumps(spec).encode())
    assert declared["counts"]["declared"]==2 and declared["items"][1]["observed_status"]==404
    request(endpoint,raw,401,auth=False)
    request(endpoint,raw,415,content_type="text/plain")
    request(endpoint,b"x"*262145,413)
    request(endpoint,b'{"private-canary":true}',422)
    request(root+"/"+str(uuid4())+"/status-contract",raw,404)
    request(f"/projects/{other}/environments/{other}/static-reports/{sid}/status-contract",raw,404)
    assert request(root)==summaries and request(root+"/"+sid)==detail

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
            expect(menu.get_by_role("button")).to_have_count(12)
            menu.get_by_role("button",name="API testing",exact=True).click()
            page.get_by_role("combobox",name="Source observation",exact=True).select_option(sid)
            page.get_by_label("OpenAPI JSON",exact=True).fill(raw.decode())
            page.get_by_role("button",name="Check observed statuses",exact=True).click()
            panel=page.get_by_test_id("status-contract-result")
            expect(panel.get_by_test_id("contract-declared")).to_have_text("1")
            expect(panel.get_by_test_id("contract-undeclared")).to_have_text("1")
            expect(panel.get_by_test_id("contract-unverified")).to_have_text("0")
            row=panel.get_by_role("row").filter(has_text="/catalog")
            expect(row).to_contain_text("404")
            expect(row).to_contain_text("Undeclared status")
            assert "private-canary" not in panel.inner_text()
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(panel).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width":1440,"height":900})
            page.get_by_label("Project",exact=True).select_option(other)
            expect(page.get_by_test_id("api-testing").get_by_text("No saved observation reports.")).to_be_visible()
            expect(panel).to_have_count(0)
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
    assert request(root)==summaries and request(root+"/"+sid)==detail
