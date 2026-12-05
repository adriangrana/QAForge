"""Real PostgreSQL/API/Chromium target configuration control, never external I/O."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def test_target_configuration_workspace():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"

    def api(path, body=None, key=None, expected=200, authorized=True):
        headers = {}
        if authorized:
            headers["Authorization"] = "Bearer " + token
        if key:
            headers["Idempotency-Key"] = str(key)
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(base + "/api/v1" + path, headers=headers,
                          data=json.dumps(body).encode() if body is not None else None)
        try:
            with urlopen(request, timeout=10) as response:
                assert response.status == expected
                return json.load(response)
        except HTTPError as exc:
            assert exc.code == expected, (path, exc.code, expected)
            return json.load(exc)

    pid = next(p["id"] for p in api("/projects")["items"] if p["name"] in
               ("Form contract workspace", "Focused backup fixture"))
    prefix = f"/projects/{pid}/environments/{pid}/targets"
    body = {"origin": "https://example.com", "paths": ["/catalog", "/"],
            "max_requests": 5, "validity_hours": 1}
    key = uuid4()
    before = api("/jobs?project_id=" + pid)["items"]
    api(prefix, expected=401, authorized=False)
    api(prefix, {**body, "origin": "http://example.com"}, uuid4(), 422)
    api(prefix, {**body, "paths": ["/?secret=x"]}, uuid4(), 422)
    api(prefix, {**body, "execution_enabled": True}, uuid4(), 422)
    api(f"/projects/{pid}/environments/{uuid4()}/targets", body, uuid4(), 404)
    other = next(p["id"] for p in api("/projects")["items"] if p["id"] != pid)
    api(f"/projects/{pid}/environments/{other}/targets", body, uuid4(), 404)
    env = api(f"/projects/{pid}/environments", {"name": "Target limit control", "max_requests": 2}, uuid4(), 201)
    other_prefix = f"/projects/{pid}/environments/{env['id']}/targets"
    api(other_prefix, body, uuid4(), 422)
    assert api(other_prefix)["items"] == []
    draft = api(prefix, body, key, 201)
    assert draft["status"] == "draft" and draft["execution_enabled"] is False
    assert api(prefix, {**body, "paths": list(reversed(body["paths"]))}, key, 201)["id"] == draft["id"]
    api(prefix, {**body, "max_requests": 6}, key, 409)
    api(prefix, {**body, "validity_hours": 2}, key, 409)
    endpoint = prefix + "/" + draft["id"]
    decision = {"policy_sha256": draft["policy_sha256"], "confirm": True}
    api(other_prefix + "/" + draft["id"] + "/approve", decision, expected=404)
    api(f"/projects/{other}/environments/{other}/targets/" + draft["id"] + "/approve", decision, expected=404)
    api(endpoint + "/approve", {**decision, "confirm": False}, expected=422)
    api(endpoint + "/approve", {**decision, "confirm": 1}, expected=422)
    api(endpoint + "/approve", {**decision, "policy_sha256": "0"*64}, expected=409)
    approved = api(endpoint + "/approve", decision)
    assert approved["status"] == "approved" and approved["execution_enabled"] is False
    assert api(endpoint + "/approve", decision)["expires_at"] == approved["expires_at"]
    revoked = api(endpoint + "/revoke", decision)
    assert revoked["status"] == "revoked"
    assert api(endpoint + "/revoke", decision)["revoked_at"] == revoked["revoked_at"]
    api(endpoint + "/approve", decision, expected=409)
    assert api(prefix)["execution_enabled"] is False
    assert api("/jobs?project_id=" + pid)["items"] == before

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block")
            denied = []
            def restrict(route):
                if route.request.url.startswith(base + "/"):
                    route.continue_()
                else:
                    denied.append(route.request.url)
                    route.abort()
            context.route("**/*", restrict)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            page.get_by_label("Project", exact=True).select_option(pid)
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Environments", exact=True).click()
            panel = page.get_by_test_id("target-config")
            expect(panel).to_be_visible()
            expect(panel.get_by_label("Base URL (HTTPS origin)")).to_have_count(0)
            panel.get_by_role("button", name="+ Configure URL").click()
            panel.get_by_label("Base URL (HTTPS origin)").fill("https://staging.example.com")
            panel.get_by_label("Exact GET routes (one per line)").fill("/catalog")
            panel.get_by_role("button", name="Save target draft").click()
            card = panel.get_by_test_id("target-policy").filter(has_text="https://staging.example.com")
            expect(card).to_contain_text("draft")
            expect(card.get_by_role("button", name="Approve read policy")).to_be_disabled()
            card.get_by_role("checkbox").check()
            card.get_by_role("button", name="Approve read policy").click()
            expect(card).to_contain_text("approved")
            persisted = next(t for t in api(prefix)["items"] if t["origin"] == "https://staging.example.com")
            assert persisted["status"] == "approved" and persisted["execution_enabled"] is False
            selector = page.get_by_label("Environment", exact=True)
            selector.select_option("all")
            expect(panel).to_have_count(0)
            selector.select_option(env["id"])
            panel.get_by_role("button", name="+ Configure URL").click()
            expect(panel.get_by_label("Target request limit")).to_have_value("2")
            expect(panel.get_by_test_id("target-policy")).to_have_count(0)
            selector.select_option(pid)
            expect(card).to_contain_text("approved")
            card.get_by_role("button", name="Revoke policy").click()
            expect(card).to_contain_text("revoked")
            assert not errors and not denied
            for width in (1440,390):
                page.set_viewport_size({"width":width,"height":900})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
    assert api("/jobs?project_id=" + pid)["items"] == before
