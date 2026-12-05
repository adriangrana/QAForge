"""Real browser acceptance of the local dashboard; separate from engine tests."""
import hashlib
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from playwright.sync_api import sync_playwright, expect
from qaforge.regression_export import export_regression


def test_dashboard():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    token = os.environ["QAFORGE_API_TOKEN"]
    assert base == "http://api:8000", "Only the isolated Compose control plane is supported"
    request = Request(base + "/api/v1/jobs", headers={"Authorization": "Bearer " + token})
    with urlopen(request, timeout=10) as response:
        jobs = json.load(response)["items"]
    completed = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "defective")
    with urlopen(Request(base + "/api/v1/runs", headers={"Authorization": "Bearer " + token}), timeout=10) as response:
        reports = json.load(response)["items"]
    job_ids = {j["id"] for j in jobs}
    standalone = next(r for r in reports if r["id"] not in job_ids)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(service_workers="block", accept_downloads=True)
            context.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(base + "/") else route.abort())
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base, wait_until="networkidle")
            page.get_by_label("Operator token").fill("invalid")
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(page.get_by_role("alert")).to_contain_text("401")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(page.get_by_role("heading", name="Test runs", exact=True)).to_be_visible()
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Overview").click()
            expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
            page.get_by_role("button", name="View test runs").click()
            history = page.get_by_test_id("job-history")
            expect(history).to_have_count(1)
            expect(page.get_by_role("heading", name="Saved reports", exact=True)).to_have_count(0)
            expect(history.locator('[data-job-id="' + completed["id"] + '"]')).to_have_count(1)
            expect(history.locator('[data-report-id="' + completed["id"] + '"]')).to_have_count(0)
            page.get_by_label("Status", exact=True).select_option("report-only")
            expect(history.locator("[data-job-id]")).to_have_count(0)
            page.get_by_label("Search jobs").fill(standalone["id"])
            historical = history.locator('[data-report-id="' + standalone["id"] + '"]')
            expect(historical).to_be_visible()
            historical.click()
            expect(page.get_by_role("heading", name="Report details", exact=True)).to_be_visible()
            expect(page.get_by_test_id("state-count")).to_have_text(str(standalone["state_count"]))
            expect(page.get_by_test_id("job-status")).to_have_count(0)
            page.get_by_label("Status", exact=True).select_option("all")
            page.get_by_label("Search jobs").fill("no-such-job")
            expect(page.get_by_text("No matching jobs.", exact=True)).to_be_visible()
            page.get_by_label("Search jobs").fill("")
            page.locator('[data-job-id="' + completed["id"] + '"]').click()
            expect(page.get_by_test_id("job-status")).to_have_text("completed")
            expect(page.get_by_test_id("events")).to_contain_text("report_committed")
            feed = page.get_by_test_id("robot-activity")
            expect(feed).to_contain_text("Navigation verified")
            expect(feed).to_contain_text("State discovered")
            expect(feed).to_contain_text("Finding confirmed")
            expect(feed).to_contain_text("Browser run finished")
            expect(feed).to_contain_text("HTTP 404")
            feed.get_by_test_id("trace-node").filter(has_text="Open dialog").click()
            expect(page.get_by_test_id("trace-output")).to_contain_text("Dialog opened (same URL)")
            lifecycle = page.get_by_test_id("events")
            expect(lifecycle.get_by_test_id("lifecycle-node")).to_have_count(3)
            lifecycle.get_by_role("button", name="Queued", exact=False).click()
            expect(page.get_by_test_id("lifecycle-output")).to_contain_text("operator_requested")
            lifecycle.get_by_role("button", name="Completed", exact=False).click()
            expect(page.get_by_test_id("lifecycle-output")).to_contain_text("report_committed")
            node = feed.get_by_test_id("trace-node").filter(has_text="HTTP 404").first
            node.click()
            expect(node).to_have_attribute("aria-pressed", "true")
            output = page.get_by_test_id("trace-output")
            expect(output).to_contain_text("HTTP 404")
            expect(output).to_contain_text("http://qaforge-demo.invalid/broken")
            feed.get_by_role("button", name="First signal", exact=True).click()
            expect(output).to_contain_text("Anomaly detected")
            feed.get_by_role("button", name="Follow latest", exact=True).click()
            expect(output).to_contain_text("Browser run finished")
            feed.get_by_text("Activity stream (", exact=False).click()
            feed.get_by_label("Show").select_option("signals")
            expect(feed.get_by_role("row").filter(has_text="Anomaly detected").first).to_be_visible()
            feed.get_by_text("Activity stream (", exact=False).click()
            for width in (1440, 1024, 390):
                page.set_viewport_size({"width":width,"height":900})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
                expect(output).to_be_visible()
            page.set_viewport_size({"width":1440,"height":900})

            page.get_by_role("button", name="Findings & tests", exact=True).click()
            expect(page.get_by_test_id("state-count")).to_have_text("5")
            expect(page.get_by_test_id("finding-count")).to_have_text("2")
            for summary in page.get_by_text("Reproduction path and evidence", exact=True).all():
                summary.click()
            images = page.get_by_test_id("evidence-image")
            expect(images).to_have_count(2)
            for image in images.all():
                expect(image).to_be_visible()
                expect(image).to_have_js_property("complete", True)
                assert image.evaluate("(img) => img.naturalWidth > 0")
            expect(page.get_by_role("button", name="Export Playwright test", exact=True)).to_have_count(2)
            with page.expect_download() as exported:
                page.get_by_role("button", name="Export Playwright test", exact=True).first.click()
            download = exported.value
            assert download.suggested_filename.endswith(".spec.ts")
            source = download.path().read_text(encoding="utf-8")
            assert "QAForge healthy oracle" in source and "@playwright/test" in source
            with page.expect_download() as png_download:
                page.get_by_role("link", name="Download PNG").first.click()
            png_file = png_download.value.path()
            assert png_file.read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))
            page.get_by_role("navigation", name="Run details").get_by_role("button", name="State explorer", exact=True).click()
            page.get_by_role("button", name="Inspect Product details", exact=True).click()
            expect(page.get_by_test_id("semantic-state-detail")).to_contain_text("Dialog open · Same URL · No navigation request")
            page.get_by_role("button", name="Inspect Resource").click()
            expect(page.get_by_test_id("selected-state")).to_contain_text("HTTP 404")
            expect(page.get_by_test_id("selected-state")).to_contain_text("2 connected transitions")
            page.get_by_role("button", name="Reset selection").click()
            expect(page.get_by_test_id("selected-state")).to_have_count(0)
            page.get_by_role("button", name="Findings & tests", exact=True).click()
            expect(page.get_by_role("button", name="Replay finding", exact=True)).to_have_count(2)
            page.get_by_label("Replay fixture", exact=True).first.select_option("clean")
            page.get_by_role("button", name="Replay finding", exact=True).first.click()
            expect(page.get_by_role("heading", name="clean replay", exact=True)).to_be_visible()
            expect(page.get_by_test_id("job-status")).to_have_text("queued")
            page.get_by_role("button", name="Cancel job", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled", timeout=10000)
            expect(page.get_by_test_id("cancelled-notice")).to_contain_text("No completed report is available.")
            expect(page.get_by_test_id("events")).to_contain_text("cancelled_before_claim")
            expect(page.get_by_test_id("events").get_by_test_id("lifecycle-node")).to_have_count(2)
            expect(page.get_by_test_id("robot-activity").get_by_test_id("trace-node")).to_have_count(0)
            page.get_by_role("button", name="+ New run", exact=True).click()
            page.get_by_label("Fixture mode").select_option("clean")
            page.get_by_label("Max actions", exact=True).fill("61")
            expect(page.get_by_role("button", name="Start job", exact=True)).to_be_disabled()
            page.get_by_label("Max actions", exact=True).fill("7")
            page.get_by_role("button", name="Start job", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("queued")
            expect(page.get_by_test_id("job-budget")).to_contain_text("7 actions")
            page.get_by_role("button", name="Cancel job", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled", timeout=10000)
            expect(page.get_by_test_id("events")).to_contain_text("cancelled_before_claim")
            page.reload(wait_until="networkidle")
            expect(page.get_by_label("Operator token")).to_be_visible()
            assert not page.evaluate("localStorage.length || sessionStorage.length")
            page.get_by_label("Operator token").fill(token)
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(page.get_by_test_id("job-status")).to_have_text("cancelled")
            expect(page.get_by_test_id("events")).to_contain_text("cancelled_before_claim")
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Projects").click()
            expect(page.get_by_test_id("project-scope")).to_contain_text("External targets disabled")
            expect(page.get_by_label("New project name")).to_have_count(0)
            page.get_by_role("button", name="+ New project", exact=True).click()
            page.get_by_role("button", name="Cancel", exact=True).click()
            expect(page.get_by_label("New project name")).to_have_count(0)
            page.get_by_role("button", name="+ New project", exact=True).click()
            page.get_by_label("Max actions", exact=True).fill("12")
            page.get_by_label("New project name").fill("Dashboard project")
            page.get_by_role("button", name="Create project", exact=True).click()
            expect(page.get_by_label("Project", exact=True).locator("option:checked")).to_have_text("Dashboard project")
            expect(page.get_by_label("New project name")).to_have_count(0)
            page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Test runs", exact=True).click()
            expect(page.get_by_text("No jobs yet.", exact=True)).to_be_visible()
            expect(page.get_by_test_id("job-history").locator("[data-job-id], [data-report-id]")).to_have_count(0)
            expect(page.get_by_role("heading", name="Saved reports", exact=True)).to_have_count(0)
            page.get_by_role("button", name="+ New run", exact=True).click()
            expect(page.get_by_label("Max actions", exact=True)).to_have_value("12")
            page.get_by_role("button", name="Back to runs", exact=True).click()
            page.get_by_label("Project", exact=True).select_option(label="Default fixture")
            expect(page.locator('[data-job-id="' + completed["id"] + '"]')).to_be_visible()
            page.get_by_role("button", name="+ New run", exact=True).click()
            expect(page.get_by_label("Max actions", exact=True)).to_have_value("60")
            for width in (1440, 1024, 390):
                page.set_viewport_size({"width":width,"height":900})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
                expect(page.get_by_role("button", name="Start job", exact=True)).to_be_visible()
            page.get_by_role("button", name="Back to runs", exact=True).click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors, errors
            context.close()
        finally:
            browser.close()


def test_evidence_api():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + os.environ["QAFORGE_API_TOKEN"]}

    def get(path):
        with urlopen(Request(base + "/api/v1" + path, headers=headers), timeout=10) as response:
            return json.load(response)

    jobs = get("/jobs")["items"]
    defective = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "defective")
    clean = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "clean")
    findings = get("/runs/" + defective["id"] + "/findings")["items"]
    artifacts = [e for f in findings for e in f["evidence"]]
    assert len(artifacts) == 2
    for item in artifacts:
        path = base + "/api/v1/runs/" + defective["id"] + "/evidence/" + item["sha256"]
        with urlopen(Request(path, headers=headers), timeout=10) as response:
            png = response.read()
            assert response.headers["Content-Type"] == "image/png"
            assert response.headers["Cache-Control"] == "no-store"
        assert png.startswith(bytes.fromhex("89504e470d0a1a0a"))
        assert len(png) == item["bytes"]
        assert hashlib.sha256(png).hexdigest() == item["sha256"]
        with pytest.raises(HTTPError) as denied:
            urlopen(path, timeout=10)
        assert denied.value.code == 401
        wrong = base + "/api/v1/runs/" + clean["id"] + "/evidence/" + item["sha256"]
        with pytest.raises(HTTPError) as missing:
            urlopen(Request(wrong, headers=headers), timeout=10)
        assert missing.value.code == 404
    with pytest.raises(HTTPError) as invalid:
        urlopen(Request(base + "/api/v1/runs/" + defective["id"] + "/evidence/not-a-hash", headers=headers), timeout=10)
    assert invalid.value.code == 404


def test_regression_export_api():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + os.environ["QAFORGE_API_TOKEN"]}

    def get(path):
        with urlopen(Request(base + "/api/v1" + path, headers=headers), timeout=10) as response:
            return json.load(response)

    jobs = get("/jobs")["items"]
    job = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "defective")
    clean = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "clean")
    worker = get("/runs/" + job["id"])["report"]["worker"]
    for finding in worker["findings"]:
        state_id = finding["state_id"]
        suffix = "/findings/" + state_id + "/regression"
        path = base + "/api/v1/runs/" + job["id"] + suffix
        with urlopen(Request(path, headers=headers), timeout=10) as response:
            assert response.headers["Content-Type"].startswith("text/plain")
            assert ".spec.ts" in response.headers["Content-Disposition"]
            assert response.read().decode() == export_regression(worker, state_id)
        with pytest.raises(HTTPError) as denied:
            urlopen(path, timeout=10)
        assert denied.value.code == 401
        with pytest.raises(HTTPError) as missing:
            urlopen(Request(base + "/api/v1/runs/" + clean["id"] + suffix, headers=headers), timeout=10)
        assert missing.value.code == 404


def test_replay_request_scope():
    base = os.environ["QAFORGE_UI_TEST_URL"]
    assert base == "http://api:8000"
    from uuid import uuid4
    headers = {"Authorization": "Bearer " + os.environ["QAFORGE_API_TOKEN"]}
    with urlopen(Request(base + "/api/v1/jobs", headers=headers), timeout=10) as response:
        jobs = json.load(response)["items"]
    job = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "defective" and j["source_run_id"] is None)
    clean = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "clean" and j["source_run_id"] is None)
    with urlopen(Request(base + "/api/v1/runs/" + job["id"] + "/findings", headers=headers), timeout=10) as response:
        state_id = json.load(response)["items"][0]["state_id"]
    suffix = "/findings/" + state_id + "/replay"
    request_headers = {**headers, "Content-Type": "application/json", "Idempotency-Key": str(uuid4())}
    path = base + "/api/v1/runs/" + job["id"] + suffix
    for url, body, h, expected in [
        (path, {"mode": "clean"}, {k: v for k, v in request_headers.items() if k != "Authorization"}, 401),
        (base + "/api/v1/runs/" + clean["id"] + suffix, {"mode": "clean"}, request_headers, 404),
        (path, {"mode": "clean", "url": "http://outside.invalid/"}, request_headers, 422),
    ]:
        with pytest.raises(HTTPError) as rejected:
            urlopen(Request(url, data=json.dumps(body).encode(), headers=h, method="POST"), timeout=10)
        assert rejected.value.code == expected


def test_activity_api():
    from uuid import uuid4
    from qaforge.activity import validate

    base = os.environ["QAFORGE_UI_TEST_URL"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + os.environ["QAFORGE_API_TOKEN"]}

    def get(path):
        with urlopen(Request(base + "/api/v1" + path, headers=headers), timeout=10) as response:
            return json.load(response)

    jobs = get("/jobs")["items"]
    job = next(j for j in jobs if j["status"] == "completed" and j["mode"] == "defective" and j["source_run_id"] is None)
    path = "/jobs/" + job["id"] + "/activity"
    activity = get(path)["items"]
    while len(activity) % 100 == 0 and activity:
        batch = get(path + "?after=" + str(activity[-1]["sequence"]))["items"]
        if not batch:
            break
        activity.extend(batch)
    assert activity
    assert [e["sequence"] for e in activity] == list(range(1, len(activity) + 1))
    for event in activity:
        validate({k: v for k, v in event.items() if k != "received_at"})
    assert activity[-1]["kind"] == "run_finished"
    assert get(path + "?after=" + str(activity[-1]["sequence"]))["items"] == []
    with pytest.raises(HTTPError) as denied:
        urlopen(base + "/api/v1" + path, timeout=10)
    assert denied.value.code == 401
    with pytest.raises(HTTPError) as missing:
        get("/jobs/" + str(uuid4()) + "/activity")
    assert missing.value.code == 404
    invalid = {k: v for k, v in activity[0].items() if k != "received_at"}
    invalid["url"] = "http://outside.invalid/"
    with pytest.raises(ValueError):
        validate(invalid)


def test_invalid_request_does_not_echo_input():
    from uuid import uuid4

    base = os.environ["QAFORGE_UI_TEST_URL"] + "/api/v1"
    canary = "QAFORGE_SYNTHETIC_SECRET_7f91c2"
    headers = {"Authorization": "Bearer " + os.environ["QAFORGE_API_TOKEN"],
               "Content-Type": "application/json", "Idempotency-Key": str(uuid4())}
    requests = [
        Request(base + "/jobs", headers=headers, data=json.dumps(
            {"mode": "clean", "max_actions": canary, canary: canary}).encode(), method="POST"),
        Request(base + "/runs/" + canary, headers=headers),
    ]
    for request in requests:
        with pytest.raises(HTTPError) as rejected:
            urlopen(request, timeout=10)
        assert rejected.value.code == 422
        body = rejected.value.read()
        assert canary.encode() not in body
        assert json.loads(body) == {"detail": "Invalid request parameters"}


def test_budget_api():
    from uuid import uuid4

    base = os.environ["QAFORGE_UI_TEST_URL"]
    assert base == "http://api:8000"
    headers = {"Authorization": "Bearer " + os.environ["QAFORGE_API_TOKEN"],
               "Content-Type": "application/json", "Idempotency-Key": str(uuid4())}

    def post(path, body=None):
        data = json.dumps(body).encode() if body is not None else b""
        with urlopen(Request(base + "/api/v1" + path, headers=headers,
                             data=data, method="POST"), timeout=10) as response:
            return json.load(response)

    for budget in ({"max_actions": 0}, {"max_actions": 61}, {"max_states": 11},
                   {"max_requests": 101}, {"seconds": 46}, {"seconds": 0},
                   {"max_actions": True}, {"max_requests": "10"}, {"max_states": 1.5}):
        with pytest.raises(HTTPError) as rejected:
            post("/jobs", {"mode": "clean", **budget})
        assert rejected.value.code == 422
    body = {"mode": "clean", "max_actions": 7, "max_states": 3,
            "max_requests": 20, "seconds": 15}
    job = post("/jobs", body)
    assert all(job[k] == v for k,v in body.items())
    try:
        assert post("/jobs", body)["id"] == job["id"]
        with pytest.raises(HTTPError) as conflict:
            post("/jobs", {**body, "max_actions": 8})
        assert conflict.value.code == 409
    finally:
        # Keep the fixture queue empty for following dispatcher tests.
        cancelled = post("/jobs/" + job["id"] + "/cancel")
        assert cancelled["status"] == "cancelled"


def test_project_api():
    from uuid import uuid4

    base = os.environ["QAFORGE_UI_TEST_URL"] + "/api/v1"
    assert base == "http://api:8000/api/v1"
    token = os.environ["QAFORGE_API_TOKEN"]
    default = "00000000-0000-4000-8000-000000000001"
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}

    def get(path):
        with urlopen(Request(base + path, headers=headers), timeout=10) as response:
            return json.load(response)

    def post(path, body, key=None):
        with urlopen(Request(base + path, headers={**headers, "Idempotency-Key": key or str(uuid4())},
                             data=json.dumps(body).encode(), method="POST"), timeout=10) as response:
            return json.load(response)

    for body in ({"name": "External", "url": "https://outside.invalid"},
                 {"name": "External", "scope_version": "external"},
                 {"name": "Writes", "methods": ["POST"]},
                 {"name": "   "}, {"name": "Invalid", "seconds": 46}):
        with pytest.raises(HTTPError) as rejected:
            post("/projects", body)
        assert rejected.value.code == 422

    p = post("/projects", {"name": "API project", "max_actions": 8})
    assert p["scope"]["external_targets"] is False
    assert p["scope"]["methods"] == ["GET"]
    assert get("/projects/" + p["id"])["max_actions"] == 8
    with pytest.raises(HTTPError) as conflict:
        post("/projects", {"name": "api project"})
    assert conflict.value.code == 409
    key = str(uuid4())
    job = post("/jobs", {"mode": "clean", "project_id": p["id"]}, key)
    try:
        assert job["max_actions"] == 8 and job["project_id"] == p["id"]
        assert post("/jobs", {"mode": "clean", "project_id": p["id"]}, key)["id"] == job["id"]
        with pytest.raises(HTTPError) as conflict:
            post("/jobs", {"mode": "clean", "project_id": default}, key)
        assert conflict.value.code == 409
        assert [j["id"] for j in get("/jobs?project_id=" + p["id"])["items"]] == [job["id"]]
        assert get("/runs?project_id=" + p["id"])["items"] == []
    finally:
        assert post("/jobs/" + job["id"] + "/cancel", {})["status"] == "cancelled"

    with pytest.raises(HTTPError) as unknown:
        post("/jobs", {"mode": "clean", "project_id": str(uuid4())})
    assert unknown.value.code == 404
    source = next(j for j in get("/jobs?project_id=" + default)["items"]
                  if j["status"] == "completed" and j["mode"] == "defective")
    state = get("/runs/" + source["id"] + "/findings")["items"][0]["state_id"]
    with pytest.raises(HTTPError) as mismatch:
        post("/runs/" + source["id"] + "/findings/" + state + "/replay",
             {"mode": "clean", "project_id": p["id"]})
    assert mismatch.value.code == 404
