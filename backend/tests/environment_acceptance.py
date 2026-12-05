"""Real API/Chromium environment workspace acceptance on disposable fixture data."""
import json
import os
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_environment_workspace():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"

    def get(path):
        with urlopen(Request(base + "/api/v1" + path, headers={"Authorization": "Bearer " + token}), timeout=10) as response:
            return json.load(response)

    project = next(p for p in get("/projects")["items"] if p["name"] in ("Form contract workspace", "Focused backup fixture"))
    pid = project["id"]
    envs = get(f"/projects/{pid}/environments")["items"]
    env = next(e for e in envs if e["name"] == "Navigation QA")
    runs = get(f"/runs?project_id={pid}&environment_id={env['id']}")["items"]
    assert len(runs) == 1 and runs[0]["finding_count"] == 2 and runs[0]["form_finding_count"] == 0
    run = runs[0]
    source = next(r for r in get(f"/runs?project_id={pid}&environment_id={pid}")["items"] if r["defective"])
    selected_insights = get(f"/projects/{pid}/insights?environment_id={env['id']}")
    all_insights = get(f"/projects/{pid}/insights")
    assert len(selected_insights["findings"]) == 2 and len(all_insights["findings"]) == 3
    assert len(all_insights["states"]) == 5 and len(all_insights["transitions"]) == 8
    for finding in all_insights["findings"]:
        observed_envs = {o["environment_id"] for o in finding["occurrences"]}
        assert observed_envs == ({pid} if finding["kind"] == "form" else {pid, env["id"]})
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block")
            context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            nav = page.get_by_role("navigation", name="Main navigation")
            page.get_by_label("Project", exact=True).select_option(pid)
            selector = page.get_by_label("Environment", exact=True)
            expect(selector).to_have_value(pid)
            expect(page.locator('[data-job-id="' + source["id"] + '"]')).to_be_visible()
            selector.select_option(env["id"])
            expect(page.locator('[data-job-id="' + run["id"] + '"]')).to_be_visible()
            expect(page.locator('[data-job-id="' + source["id"] + '"]')).to_have_count(0)
            nav.get_by_role("button", name="Settings", exact=True).click()
            expect(page.get_by_test_id("project-scope")).to_contain_text("http-demo-v1")
            expect(page.get_by_test_id("project-scope")).not_to_contain_text("Authorized stateless POST")
            page.get_by_role("button", name="Configure next run", exact=True).click()
            expect(page.get_by_label("Max actions", exact=True)).to_have_value("50")
            selector.select_option("all")
            expect(page.get_by_role("button", name="Start job", exact=True)).to_be_disabled()
            nav.get_by_role("button", name="Test runs", exact=True).click()
            expect(page.locator('[data-job-id="' + run["id"] + '"]')).to_be_visible()
            expect(page.locator('[data-job-id="' + source["id"] + '"]')).to_be_visible()
            expect(page.get_by_role("button", name="+ New run", exact=True)).to_be_disabled()
            nav.get_by_role("button", name="Findings", exact=True).click()
            expect(page.get_by_test_id("aggregate-finding-count")).to_have_text("3")
            expect(page.get_by_test_id("finding-group").filter(has_text="2 environments")).to_have_count(2)
            selector.select_option(env["id"])
            expect(page.get_by_test_id("aggregate-finding-count")).to_have_text("2")
            expect(page.get_by_test_id("finding-group").filter(has_text="2 environments")).to_have_count(0)
            nav.get_by_role("button", name="State explorer", exact=True).click()
            expect(page.get_by_test_id("aggregate-state-count")).to_have_text("5")
            for width in (1440, 1024, 390):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
            page.set_viewport_size({"width": 1440, "height": 900})
            nav.get_by_role("button", name="Projects", exact=True).click()
            expect(page.get_by_label("New project name")).to_have_count(0)
            page.get_by_role("button", name="+ New project", exact=True).click()
            expect(page.get_by_label("New project name")).to_be_visible()
            page.get_by_role("button", name="Cancel", exact=True).click()
            expect(page.get_by_label("New project name")).to_have_count(0)
            expect(page.get_by_label("Environment name", exact=True)).to_have_count(0)
            page.get_by_role("button", name="Manage environments", exact=True).click()
            expect(page.get_by_role("heading", name="Selected environment")).to_be_visible()
            expect(page.get_by_label("Environment name", exact=True)).to_have_count(0)
            page.get_by_role("button", name="+ New environment", exact=True).click()
            page.get_by_role("button", name="Cancel", exact=True).click()
            expect(page.get_by_label("Environment name", exact=True)).to_have_count(0)
            page.get_by_role("button", name="+ New environment", exact=True).click()
            name = "UI synthetic " + uuid4().hex[:8]
            page.get_by_label("Environment name", exact=True).fill(name)
            page.get_by_label("Environment policy", exact=True).select_option("http-demo-v1")
            page.get_by_label("Environment action limit", exact=True).fill("33")
            page.get_by_role("button", name="Create environment", exact=True).click()
            expect(selector.locator("option:checked")).to_have_text(name)
            created = next(e for e in get(f"/projects/{pid}/environments")["items"] if e["name"] == name)
            assert created["max_actions"] == 33 and created["scope"]["methods"] == ["GET"]
            nav.get_by_role("button", name="Test runs", exact=True).click()
            expect(page.get_by_text("No jobs yet.", exact=True)).to_be_visible()
            expect(page.locator('[data-job-id="' + run["id"] + '"]')).to_have_count(0)
            assert not errors, errors
        finally:
            browser.close()
