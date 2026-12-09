"""Actual browser -> scoped API -> trusted host -> saved lab observations."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("QAFORGE_UI_TEST_URL", "")
TOKEN = os.environ.get("QAFORGE_API_TOKEN", "")
ENV_NAME = "Northstar dashboard QA"


def api(path, method="GET", body=None, key=None, *, status=200, authorized=True):
    assert BASE == "http://api:8000"
    headers = {"Content-Type": "application/json"}
    if authorized:
        headers["Authorization"] = "Bearer " + TOKEN
    if key:
        headers["Idempotency-Key"] = str(key)
    req = Request(BASE + "/api/v1" + path, headers=headers,
                  data=json.dumps(body).encode("ascii") if body is not None else None, method=method)
    try:
        with urlopen(req, timeout=10) as response:
            assert response.status == status
            return json.load(response)
    except HTTPError as exc:
        assert exc.code == status, (path, exc.code, status)
        return None


def scope():
    project = next(p for p in api("/projects")["items"] if p["name"] == "Focused backup fixture")
    pid = project["id"]
    env = next((e for e in api(f"/projects/{pid}/environments")["items"] if e["name"] == ENV_NAME), None)
    return pid, env


def browser_page(browser, pid, eid):
    context = browser.new_context(service_workers="block")
    external = []
    def restrict(route):
        if route.request.url.startswith(BASE + "/"):
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()
    context.route("**/*", restrict)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text)
            if "same key" in message.text.lower() or "duplicate key" in message.text.lower() else None)
    page.goto(BASE, wait_until="domcontentloaded")
    page.get_by_label("Operator token").fill(TOKEN)
    page.get_by_role("button", name="Connect", exact=True).click()
    page.get_by_label("Project", exact=True).select_option(pid)
    page.get_by_label("Environment", exact=True).select_option(eid)
    page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Environments", exact=True).click()
    expect(page.get_by_test_id("lab-runs")).to_be_visible()
    return context, page, external, errors


def test_queue_from_dashboard():
    pid, env = scope()
    assert env is None
    env = api(f"/projects/{pid}/environments", "POST", {"name": ENV_NAME}, uuid4(), status=201)
    eid = env["id"]
    assert eid != pid
    root = f"/projects/{pid}/environments/{eid}"
    lab = root + "/lab-runs"
    api(lab, status=401, authorized=False)
    api(lab, "POST", {"profile": "clean", "confirm": False}, uuid4(), status=422)
    api(lab, "POST", {"profile": "clean", "confirm": True, "url": "https://example.com"}, uuid4(), status=422)
    api(root + "/targets", "POST", {"origin": "https://northstar-clean.qaforge.example", "paths": ["/"],
                                    "max_requests": 4, "validity_hours": 1}, uuid4(), status=422)
    # Ordinary approved external policy must never become a lab request.
    ordinary = api(root + "/targets", "POST", {"origin": "https://example.com", "paths": ["/"],
                                              "max_requests": 4, "validity_hours": 1}, uuid4(), status=201)
    api(root + "/targets/" + ordinary["id"] + "/approve", "POST",
        {"confirm": True, "policy_sha256": ordinary["policy_sha256"]})
    assert api(lab)["items"] == []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context, page, external, errors = browser_page(browser, pid, eid)
            panel = page.get_by_test_id("lab-runs")
            button = panel.get_by_role("button", name="Launch lab exploration")
            expect(button).to_be_disabled()
            for variant in ("clean", "defective", "clean"):
                panel.get_by_label("Lab version").select_option(variant)
                panel.get_by_role("checkbox").check()
                before = len(api(lab)["items"])
                button.click()
                expect(panel.locator("[data-lab-id]")).to_have_count(before + 1)
            items = api(lab)["items"]
            assert len(items) == 3 and all(item["status"] == "queued" for item in items)
            assert all(item["external_execution"] is False and item["session_id"] is None for item in items)
            latest = items[0]
            panel.locator(f'[data-lab-id="{latest["id"]}"]').get_by_role("button", name="Cancel lab run").click()
            expect(panel.locator(f'[data-lab-id="{latest["id"]}"]')).to_contain_text("revoked")
            context.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
    items = api(lab)["items"]
    assert [item["status"] for item in items].count("queued") == 2
    assert [item["status"] for item in items].count("revoked") == 1
    queued = next(item for item in items if item["status"] == "queued")
    same = api(lab, "POST", {"profile": queued["profile"], "confirm": True}, queued["id"], status=202)
    assert same["id"] == queued["id"] and same["expires_at"] == queued["expires_at"]
    alternative = "clean" if queued["profile"] == "defective" else "defective"
    api(lab, "POST", {"profile": alternative, "confirm": True}, queued["id"], status=409)
    api(f"/projects/{pid}/environments/{pid}/lab-runs/{queued['id']}", status=404)
    api(root + "/targets/" + queued["id"] + "/approve", "POST",
        {"confirm": True, "policy_sha256": queued["policy_sha256"]}, status=404)
    assert len(api(root + "/targets")["items"]) == 1


def test_results_from_dashboard():
    pid, env = scope()
    assert env is not None
    eid = env["id"]
    root = f"/projects/{pid}/environments/{eid}"
    items = api(root + "/lab-runs")["items"]
    completed = {item["profile"]: item for item in items if item["status"] == "completed"}
    assert set(completed) == {"clean", "defective"}
    assert len([item for item in items if item["status"] == "revoked"]) == 2
    assert all(item["requests_used"] == 0 and item["session_id"] is None
               for item in items if item["status"] == "revoked")
    reports = api(root + "/static-reports")["items"]
    assert len(reports) == 2
    for variant, item in completed.items():
        assert item["session_id"] == item["id"] and item["requests_used"] == 4
        detail = api(root + "/static-reports/" + item["session_id"])
        assert detail["report_sha256"] == item["report_sha256"]
        assert detail["project_id"] == pid and detail["environment_id"] == eid
        assert detail["report"]["classification"] == "observations_only"
        assert [s["path"] for s in detail["report"]["states"]] == ["/", "/catalog", "/orders", "/support"]
        assert [s["http_status"] for s in detail["report"]["states"]] == ([200] * 4 if variant == "clean" else [200,404,500,200])
        assert all(s["outcome"] == "observed" for s in detail["report"]["states"])
        assert api(root + "/lab-runs/" + item["id"] + "/cancel", "POST")["status"] == "completed"
    assert api(f"/projects/{pid}/environments/{pid}/static-reports")["items"] == []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context, page, external, errors = browser_page(browser, pid, eid)
            panel = page.get_by_test_id("lab-runs")
            for item in completed.values():
                row = panel.locator(f'[data-lab-id="{item["id"]}"]')
                expect(row).to_contain_text("completed")
                expect(row).to_contain_text("4/4")
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Reports", exact=True).click()
            page.get_by_role("navigation", name="Report type").get_by_role("button", name="Static observations", exact=True).click()
            selector = page.get_by_label("Observation report", exact=True)
            # Both reports have four pages and the same paths. Counts alone
            # do not establish that the asynchronous selection has settled.
            # Bind assertions to the loaded session AND report digest; then
            # require exactly one detail and all four exact status cells.
            for variant in ("defective", "clean", "defective", "clean"):
                item = completed[variant]
                selector.select_option(item["session_id"])
                expect(selector).to_have_value(item["session_id"])
                details = page.get_by_test_id("static-report-detail")
                report = details.and_(page.locator(
                    f'[data-session-id="{item["session_id"]}"][data-report-sha256="{item["report_sha256"]}"]'))
                expect(report).to_be_visible()
                expect(details).to_have_count(1)
                expect(report.get_by_test_id("static-observed-count")).to_have_text("4")
                table = report.get_by_role("table", name="Observed pages", exact=True)
                expect(table).to_have_count(1)
                expect(table.get_by_role("row")).to_have_count(5)
                expected_statuses = [200] * 4 if variant == "clean" else [200, 404, 500, 200]
                for path, status in zip(("/", "/catalog", "/orders", "/support"), expected_statuses):
                    row = table.get_by_role("row").filter(
                        has=page.get_by_role("cell", name=path, exact=True))
                    expect(row).to_have_count(1)
                    expect(row.get_by_role("cell").nth(1)).to_have_text(str(status))
                expect(details).to_have_count(1)
                expect(details).to_have_attribute("data-session-id", item["session_id"])
                expect(page.get_by_test_id("static-comparison")).to_have_count(1)
            page.get_by_label("Environment", exact=True).select_option(pid)
            expect(page.get_by_test_id("static-reports-empty")).to_be_visible()
            expect(details).to_have_count(0)
            expect(page.get_by_test_id("static-comparison")).to_have_count(0)
            page.get_by_label("Environment", exact=True).select_option(eid)
            expect(selector).to_be_visible()
            selector.select_option(completed["defective"]["session_id"])
            expect(details).to_have_count(1)
            expect(details).to_have_attribute("data-session-id", completed["defective"]["session_id"])
            expect(page.get_by_test_id("static-comparison")).to_have_count(1)
            context.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
