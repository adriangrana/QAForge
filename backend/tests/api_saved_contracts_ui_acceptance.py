"""Native persisted reusable synthetic contracts; no external traffic."""
import json
from urllib.parse import quote
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright
from api_json_jobs_ui_acceptance import BASE,TOKEN,request,project_id,workspace
from qaforge.api_json_job import preset_bytes,preset_digest,result_digest
from qaforge.api_json_saved import canonical_contract


def save(path,name,raw,status=200,auth=True):
    headers={"Content-Type":"application/json"}
    if auth:
        headers["Authorization"]="Bearer "+TOKEN
    try:
        with urlopen(Request(BASE+"/api/v1"+path+"?name="+quote(name),headers=headers,data=raw,method="POST"),timeout=10) as response:
            assert response.status==status
            return json.load(response)
    except HTTPError as error:
        assert error.code==status,error.code
        return None


def test_queue_saved_contract():
    pid=project_id()
    root=f"/projects/{pid}/environments/{pid}"
    contracts=root+"/api-json-contracts"
    jobs=root+"/api-json-jobs"
    other=request("/projects","POST",{"name":"Saved contract isolation control"},201,key=uuid4())["id"]
    foreign=f"/projects/{other}/environments/{other}"
    spec=json.loads(preset_bytes())
    spec["paths"]={"/api/health":spec["paths"]["/api/health"]}
    schema=spec["paths"]["/api/health"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    schema["properties"]["ready"]["const"]=False
    spec["info"]={"title":"private-canary","version":"1"}
    raw=json.dumps(spec).encode()
    assert request(contracts,status=401,auth=False) is None
    save(contracts,"Health custom",raw,401,auth=False)
    save(contracts,"Health custom",raw.replace(b"http://qaforge-api.invalid",b"https://example.com"),422)
    save(contracts,"Health custom",b"x"*16385,413)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        try:
            page,errors,external=workspace(browser,pid)
            panel=page.get_by_test_id("api-json-jobs")
            expect(panel.get_by_text("No JSON jobs yet.")).to_be_visible()
            expect(panel.get_by_label("Contract name",exact=True)).to_have_count(0)
            panel.get_by_role("button",name="+ New contract",exact=True).click()
            expect(panel.get_by_label("Contract name",exact=True)).to_be_visible()
            panel.get_by_role("button",name="Use health example",exact=True).click()
            expect(panel.get_by_label("Synthetic OpenAPI JSON",exact=True)).not_to_have_value("")
            panel.get_by_role("button",name="Cancel",exact=True).click()
            expect(panel.get_by_label("Contract name",exact=True)).to_have_count(0)
            assert request(contracts)["items"]==[]
            panel.get_by_role("button",name="+ New contract",exact=True).click()
            expect(panel.get_by_label("Synthetic OpenAPI JSON",exact=True)).to_have_value("")
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                editor=panel.get_by_label("Synthetic OpenAPI JSON",exact=True)
                expect(editor).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert editor.evaluate("(el) => el.getBoundingClientRect().width <= el.parentElement.getBoundingClientRect().width + 1")
            page.set_viewport_size({"width":1440,"height":900})
            panel.get_by_label("Contract name",exact=True).fill("Health custom")
            panel.get_by_label("Synthetic OpenAPI JSON",exact=True).fill(raw.decode())
            panel.get_by_role("button",name="Save API contract",exact=True).click()
            selector=panel.get_by_role("combobox",name="API contract",exact=True)
            expect(selector.locator("option")).to_have_count(2)
            item=request(contracts)["items"][0]
            expect(selector).to_have_value(item["id"])
            expect(panel.get_by_label("Contract name",exact=True)).to_have_count(0)
            expect(panel.get_by_role("table",name="Saved API contracts").get_by_role("row").filter(has_text="Health custom")).to_have_count(1)
            panel.get_by_role("button",name="Queue JSON contract",exact=True).click()
            expect(panel.locator("[data-json-job]")).to_have_count(1)
            panel.get_by_role("combobox",name="JSON fixture mode",exact=True).select_option("defective")
            panel.get_by_role("button",name="Queue JSON contract",exact=True).click()
            expect(panel.locator("[data-json-job]")).to_have_count(2)
            selector.select_option("")
            panel.get_by_role("combobox",name="JSON fixture mode",exact=True).select_option("clean")
            panel.get_by_role("button",name="Queue JSON contract",exact=True).click()
            expect(panel.locator("[data-json-job]")).to_have_count(3)
            page.get_by_label("Project",exact=True).select_option(other)
            expect(panel.get_by_text("No JSON jobs yet.")).to_be_visible()
            expect(selector.locator("option")).to_have_count(1)
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
    assert item["operation_count"]==1 and item["contract_sha256"]==canonical_contract(raw)[1]
    assert "private-canary" not in json.dumps(item)
    assert save(contracts,"Health custom",raw)==item
    save(contracts,"Different name",raw,409)
    save(contracts,"Health custom",preset_bytes(),409)
    request(foreign+"/api-json-jobs","POST",{"mode":"clean","contract_id":item["id"]},404,key=uuid4())
    assert request(foreign+"/api-json-contracts")["items"]==[]
    key=uuid4()
    body={"mode":"clean","contract_id":item["id"]}
    cancelled=request(jobs,"POST",body,202,key=key)
    assert request(jobs,"POST",body,202,key=key)==cancelled
    request(jobs,"POST",{"mode":"clean"},409,key=key)
    assert request("/jobs/"+cancelled["id"]+"/cancel","POST")["status"]=="cancelled"


def test_persisted_saved_contract():
    pid=project_id()
    root=f"/projects/{pid}/environments/{pid}"
    item=request(root+"/api-json-contracts")["items"][0]
    jobs=request(root+"/api-json-jobs")["items"]
    assert len(jobs)==4
    completed=[j for j in jobs if j["status"]=="completed"]
    assert len(completed)==3
    saved=[j for j in completed if j["api_saved_contract_id"]==item["id"]]
    assert len(saved)==2
    for j in saved:
        result=j["api_result"]
        assert result["contract_sha256"]==item["contract_sha256"]==j["api_contract_sha256"]
        assert result_digest(result)==j["api_result_sha256"]
        assert result["audit"]["accepted"]==1 and len(result["items"])==1
        assert result["all_matched"]==(j["mode"]=="defective")
        assert result["items"][0]["outcome"]==("matched" if j["mode"]=="defective" else "value_mismatch")
    builtin=next(j for j in completed if j["api_saved_contract_id"] is None)
    assert builtin["api_contract_sha256"]==preset_digest() and builtin["api_result"]["counts"]=={"matched":3}
    clean=next(j for j in saved if j["mode"]=="clean")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        try:
            page,errors,external=workspace(browser,pid)
            panel=page.get_by_test_id("api-json-jobs")
            panel.locator('[data-json-job="'+clean["id"]+'"]').get_by_role("button",name="Open API job").click()
            page.get_by_role("navigation",name="Run details").get_by_role("button",name="JSON contract result",exact=True).click()
            result=page.get_by_test_id("api-json-result")
            expect(result.get_by_test_id("json-mismatches")).to_have_text("1")
            expect(result.get_by_role("row").filter(has_text="/api/health")).to_contain_text("value_mismatch")
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(result).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
