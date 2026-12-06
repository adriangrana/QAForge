"""Read-only scoped native TLS JSON evidence; no new target execution."""
from uuid import uuid4
from playwright.sync_api import expect,sync_playwright
from api_json_jobs_ui_acceptance import request,project_id,workspace
from qaforge.target_json_report import report_digest


def test_native_tls_json_report():
    pid=project_id()
    root=f"/projects/{pid}/environments/{pid}/tls-json-reports"
    listing=request(root)
    assert listing["project_id"]==listing["environment_id"]==pid
    assert len(listing["items"])==1
    row=listing["items"][0]
    sid=row["session_id"]
    assert row==request(root+"/"+sid)
    assert row["source_kind"]=="controlled_tls_fixture"
    assert row["report_sha256"]==report_digest(row["report"])
    assert row["report"]["counts"]=={"matched":1,"value_mismatch":1}
    assert row["launch_manifest_sha256"]==row["report"]["launch_manifest_sha256"]
    assert "launch_manifest" not in row
    request(root,status=401,auth=False)
    request(root+"/"+str(uuid4()),status=404)
    request(root,"POST",{},405)
    assert request(f"/projects/{pid}/environments/{pid}/static-reports")["items"]==[]
    other=request("/projects","POST",{"name":"TLS report isolation control"},201,key=uuid4())["id"]
    foreign=f"/projects/{other}/environments/{other}/tls-json-reports"
    assert request(foreign)["items"]==[]
    request(foreign+"/"+sid,status=404)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        try:
            page,errors,external=workspace(browser,pid)
            panel=page.get_by_test_id("tls-json-reports")
            select=panel.get_by_role("combobox",name="TLS JSON report",exact=True)
            expect(select.locator("option")).to_have_count(2)
            select.select_option(sid)
            expect(panel.get_by_test_id("tls-json-matched")).to_have_text("1")
            expect(panel.get_by_test_id("tls-json-mismatches")).to_have_text("1")
            expect(panel.get_by_role("row").filter(has_text="/api/inventory")).to_contain_text("value_mismatch")
            for width in (1440,1024,390):
                page.set_viewport_size({"width":width,"height":900})
                expect(panel.get_by_test_id("tls-json-result")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_label("Project",exact=True).select_option(other)
            expect(panel.get_by_text("No saved TLS JSON reports.")).to_be_visible()
            assert not errors and not external,(errors,external)
        finally:
            browser.close()
