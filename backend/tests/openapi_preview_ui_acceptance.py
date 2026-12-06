"""Authenticated, scoped offline OpenAPI preview against real target records."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright


def test_openapi_contract_preview():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000"

    def request(path, body=None, status=200, auth=True):
        headers = {"Authorization": "Bearer " + token} if auth else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            with urlopen(Request(base + "/api/v1" + path, headers=headers, data=body), timeout=10) as response:
                assert response.status == status
                return json.load(response)
        except HTTPError as error:
            assert error.code == status, error.code
            assert b"private-canary" not in error.read()
            return None

    projects = request("/projects")["items"]
    pid = next(p["id"] for p in projects if p["name"] == "Focused backup fixture")
    other = next(p["id"] for p in projects if p["name"] == "Report isolation control")
    root = f"/projects/{pid}/environments/{pid}/targets"
    target = request(root)["items"][0]
    endpoint = root + "/" + target["id"] + "/openapi-preview"
    contract = {"openapi": "3.1.0", "servers": [{"url": target["origin"]}],
                "paths": {"/catalog": {"get": {"responses": {"200": {}, "404": {}},
                                               "description": "private-canary"}, "post": {}},
                          "/private-canary": {"get": {"responses": {"200": {}}}}}}
    raw = json.dumps(contract).encode()
    before = request(root)
    result = request(endpoint, raw)
    assert result["eligible"] == [{"path": "/catalog", "method": "GET", "declared_statuses": [200, 404]}]
    assert result["policy_sha256"] == target["policy_sha256"] and not result["persisted"] and not result["execution_enabled"]
    assert "private-canary" not in json.dumps(result)
    request(endpoint, raw, 401, auth=False)
    request(f"/projects/{other}/environments/{other}/targets/{target['id']}/openapi-preview", raw, 404)
    request(endpoint, b"x"*262145, 413)
    request(endpoint, b'{"private-canary":true}', 422)
    assert request(root) == before

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block")
            external = []
            def restrict(route):
                if route.request.url.startswith(base + "/"):
                    route.continue_()
                else:
                    external.append(route.request.url)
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
            panel.get_by_role("button", name="Preview OpenAPI contract", exact=True).first.click()
            preview = panel.get_by_test_id("openapi-preview")
            preview.get_by_label("OpenAPI JSON").fill(raw.decode())
            preview.get_by_role("button", name="Preview contract", exact=True).click()
            result = preview.get_by_test_id("openapi-result")
            expect(result).to_contain_text("1 eligible GET operations")
            expect(result).to_contain_text("/catalog")
            expect(result).to_contain_text("200, 404")
            assert "private-canary" not in result.inner_text()
            page.get_by_label("Project", exact=True).select_option(other)
            expect(preview).to_have_count(0)
            assert not errors and not external, (errors, external)
        finally:
            browser.close()
