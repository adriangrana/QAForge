"""Disposable Playwright acceptance suite for UX/UI remediation (BUG-001..BUG-008 & REV-001..REV-005)."""
import json
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("QAFORGE_UI_TEST_URL", "")
TOKEN = os.environ.get("QAFORGE_API_TOKEN", "")
DEFAULT_PROJECT_ID = "00000000-0000-4000-8000-000000000001"
LAB_ENV_NAME = "Northstar dashboard QA"

JS_UX_METRICS = r"""() => {
  const vw = window.innerWidth;
  const docSW = document.documentElement.scrollWidth;
  const bodySW = document.body.scrollWidth;
  const overflowX = Math.max(docSW, bodySW) > vw + 1;

  function parseRGB(str) {
    const m = str && str.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    return m ? [+m[1], +m[2], +m[3]] : null;
  }
  function lum([r, g, b]) {
    return [r, g, b].map(v => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    }).reduce((a, c, i) => a + c * [0.2126, 0.7152, 0.0722][i], 0);
  }
  function bgOf(el) {
    let cur = el;
    while (cur && cur !== document.documentElement) {
      const bg = getComputedStyle(cur).backgroundColor;
      if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return parseRGB(bg);
      cur = cur.parentElement;
    }
    return [255, 255, 255];
  }
  const lowContrast = [];
  for (const el of document.querySelectorAll('p, span, a, button, th, td, label, h1, h2, h3')) {
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || !el.getClientRects().length) continue;
    const rect = el.getBoundingClientRect();
    if (rect.right <= 0 || rect.left >= vw) continue;
    const txt = Array.from(el.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join('');
    if (!txt || txt.length < 2) continue;
    const fg = parseRGB(cs.color);
    const bg = bgOf(el);
    if (!fg || !bg) continue;
    const l1 = lum(fg), l2 = lum(bg);
    const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    const fs = parseFloat(cs.fontSize);
    const bold = parseInt(cs.fontWeight, 10) >= 700;
    const threshold = (fs >= 18.66 && bold) || fs >= 24 ? 3.0 : 4.5;
    if (ratio < threshold && lowContrast.length < 10) {
      lowContrast.push({ text: txt.slice(0, 35), ratio: Math.round(ratio * 100) / 100, fs: Math.round(fs) });
    }
  }
  const navCaptions = Array.from(document.querySelectorAll('.nav-caption')).map(el => {
    const cs = getComputedStyle(el);
    const fg = parseRGB(cs.color);
    const bg = bgOf(el);
    const l1 = lum(fg), l2 = lum(bg);
    return {
      text: el.innerText.trim(),
      fs: parseFloat(cs.fontSize),
      ratio: Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100
    };
  });
  return { vw, docSW, overflowX, lowContrastCount: lowContrast.length, lowContrast, navCaptions };
}"""


def api(path, method="GET", body=None, key=None, *, status=200):
    assert BASE == "http://api:8000"
    headers = {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = str(key)
    req = Request(
        BASE + "/api/v1" + path,
        headers=headers,
        data=json.dumps(body).encode("ascii") if body is not None else None,
        method=method,
    )
    try:
        with urlopen(req, timeout=10) as response:
            assert response.status == status
            return json.load(response)
    except HTTPError as exc:
        assert exc.code == status, (path, exc.code, status)
        return None


def lab_scope():
    project = next(p for p in api("/projects")["items"] if p["name"] == "Focused backup fixture")
    pid = project["id"]
    env = next(e for e in api(f"/projects/{pid}/environments")["items"] if e["name"] == LAB_ENV_NAME)
    return pid, env["id"]


def new_page(browser, width=1440, height=900):
    context = browser.new_context(viewport={"width": width, "height": height}, service_workers="block")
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
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on(
        "console",
        lambda msg: errors.append(msg.text)
        if "same key" in msg.text.lower() or "duplicate key" in msg.text.lower()
        else None,
    )
    return context, page, external, errors


def login(page, url=None):
    page.goto(url or BASE, wait_until="domcontentloaded")
    page.get_by_label("Operator token").fill(TOKEN)
    page.get_by_role("button", name="Connect", exact=True).click()
    expect(page.locator("header.topbar")).to_be_visible(timeout=15000)


def nav(page, label):
    if page.viewport_size["width"] < 768:
        toggle = page.locator("button.menu-toggle")
        if toggle.get_attribute("aria-expanded") != "true":
            toggle.click()
    page.get_by_role("navigation", name="Main navigation").get_by_role("button", name=label, exact=True).click()


def test_rev001_idempotency_preserves_key_on_ambiguous_errors():
    pid, eid = lab_scope()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            ctx, page, external, errors = new_page(browser)
            login(page)
            nav(page, "Projects")
            expect(page.get_by_role("button", name="+ New project", exact=True)).to_be_enabled()

            # 1. Ambiguous HTTP 408 on POST /api/v1/projects must preserve Idempotency-Key.
            seen_project_keys = []
            project_name = "Idem Project " + uuid4().hex[:8]

            def handle_project_post(route):
                if route.request.method != "POST":
                    route.continue_()
                    return
                seen_project_keys.append(route.request.headers.get("idempotency-key"))
                if len(seen_project_keys) == 1:
                    route.fulfill(status=408, content_type="application/json", body='{"detail":"timeout"}')
                else:
                    route.continue_()

            page.route(BASE + "/api/v1/projects", handle_project_post)
            page.get_by_role("button", name="+ New project", exact=True).click()
            page.get_by_label("New project name").fill(project_name)
            page.get_by_role("button", name="Create project", exact=True).click()
            expect(page.get_by_role("alert")).to_contain_text("408")
            retry_btn = page.get_by_role("button", name="Retry project", exact=True)
            expect(retry_btn).to_be_visible()
            retry_btn.click()
            expect(page.locator("main").get_by_role("button", name=project_name)).to_be_visible(timeout=10000)
            assert len(seen_project_keys) == 2
            assert seen_project_keys[0] and seen_project_keys[0] == seen_project_keys[1]
            matching = [p for p in api("/projects")["items"] if p["name"] == project_name]
            assert len(matching) == 1
            page.unroute(BASE + "/api/v1/projects", handle_project_post)

            # 2. Ambiguous HTTP 429 on POST .../targets must preserve Idempotency-Key.
            page.get_by_label("Project", exact=True).select_option(pid)
            expect(page.locator(f'#environment option[value="{eid}"]')).to_be_attached()
            page.get_by_label("Environment", exact=True).select_option(eid)
            nav(page, "Environments")
            expect(page.get_by_test_id("target-config")).to_be_visible()

            target_url = f"{BASE}/api/v1/projects/{pid}/environments/{eid}/targets"
            seen_target_keys = []
            origin = f"https://idem-{uuid4().hex[:8]}.example.com"

            def handle_target_post(route):
                if route.request.method != "POST":
                    route.continue_()
                    return
                seen_target_keys.append(route.request.headers.get("idempotency-key"))
                if len(seen_target_keys) == 1:
                    route.fulfill(status=429, content_type="application/json", body='{"detail":"rate limited"}')
                else:
                    route.continue_()

            page.route(target_url, handle_target_post)
            page.get_by_role("button", name="+ Configure URL", exact=True).click()
            page.get_by_label("Base URL (HTTPS origin)").fill(origin)
            page.get_by_role("button", name="Save target draft", exact=True).click()
            expect(page.get_by_test_id("target-config").get_by_role("alert")).to_contain_text("429")
            retry_target = page.get_by_role("button", name="Retry target draft", exact=True)
            expect(retry_target).to_be_visible()
            # Cancel stays disabled while uncertain pending operation exists.
            expect(page.get_by_test_id("target-config").get_by_role("button", name="Cancel", exact=True)).to_be_disabled()
            retry_target.click()
            expect(page.get_by_test_id("target-config")).to_contain_text(origin)
            assert len(seen_target_keys) == 2
            assert seen_target_keys[0] and seen_target_keys[0] == seen_target_keys[1]
            created_targets = [t for t in api(f"/projects/{pid}/environments/{eid}/targets")["items"] if t["origin"] == origin]
            assert len(created_targets) == 1
            page.unroute(target_url, handle_target_post)

            # 3. Definitive 422 clears pending state and re-enables Cancel.
            page.get_by_role("button", name="+ Configure URL", exact=True).click()
            page.get_by_label("Base URL (HTTPS origin)").fill("https://northstar-clean.qaforge.example")
            page.get_by_role("button", name="Save target draft", exact=True).click()
            expect(page.get_by_test_id("target-config").get_by_role("alert")).to_contain_text("Invalid target configuration (HTTP 422)")
            cancel_btn = page.get_by_test_id("target-config").get_by_role("button", name="Cancel", exact=True)
            expect(cancel_btn).to_be_enabled()
            cancel_btn.click()

            ctx.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()


def test_rev002_navigation_hash_recovery_and_persistence():
    pid, eid = lab_scope()
    bogus_project = str(uuid4())
    bogus_env = str(uuid4())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            # 1. Default project + nonexistent environment UUID (previously stuck on 404).
            ctx, page, external, errors = new_page(browser)
            login(page, f"{BASE}/#page=environments&project={DEFAULT_PROJECT_ID}&env={bogus_env}")
            expect(page.get_by_label("Project", exact=True)).to_have_value(DEFAULT_PROJECT_ID)
            expect(page.get_by_label("Environment", exact=True)).to_have_value(DEFAULT_PROJECT_ID)
            expect(page.get_by_test_id("lab-runs")).to_be_visible()
            assert not page.evaluate("localStorage.length || sessionStorage.length")
            assert TOKEN not in page.url
            ctx.close()
            assert not errors, errors
            assert not external, external

            # 2. Default project + environment belonging to ANOTHER project.
            ctx, page, external, errors = new_page(browser)
            login(page, f"{BASE}/#page=overview&project={DEFAULT_PROJECT_ID}&env={eid}")
            expect(page.get_by_label("Project", exact=True)).to_have_value(DEFAULT_PROJECT_ID)
            expect(page.get_by_label("Environment", exact=True)).to_have_value(DEFAULT_PROJECT_ID)
            expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
            ctx.close()
            assert not errors, errors
            assert not external, external

            # 3. Nonexistent project UUID -> recovers to default project & environment.
            ctx, page, external, errors = new_page(browser)
            login(page, f"{BASE}/#page=reports&project={bogus_project}&env={bogus_env}")
            expect(page.get_by_label("Project", exact=True)).to_have_value(DEFAULT_PROJECT_ID)
            expect(page.get_by_label("Environment", exact=True)).to_have_value(DEFAULT_PROJECT_ID)
            expect(page.get_by_role("heading", name="Reports", exact=True)).to_be_visible()
            ctx.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()


def test_rev003_exact_static_report_identity_and_hash_sync():
    pid, eid = lab_scope()
    runs = api(f"/projects/{pid}/environments/{eid}/lab-runs")["items"]
    completed = {r["profile"]: r for r in runs if r["status"] == "completed"}
    assert set(completed) == {"clean", "defective"}
    clean_id = completed["clean"]["session_id"]
    defective_id = completed["defective"]["session_id"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            ctx, page, external, errors = new_page(browser)
            login(page)
            page.get_by_label("Project", exact=True).select_option(pid)
            expect(page.locator(f'#environment option[value="{eid}"]')).to_be_attached()
            page.get_by_label("Environment", exact=True).select_option(eid)
            nav(page, "Environments")
            expect(page.get_by_test_id("lab-runs")).to_be_visible()

            # 1. Click Open report for defective run -> lands on exact session with 1 detail + 1 comparison.
            defective_row = page.locator(f'[data-lab-id="{defective_id}"]')
            defective_row.get_by_role("button", name="Open report", exact=True).click()
            detail = page.get_by_test_id("static-report-detail")
            expect(detail).to_have_count(1)
            expect(detail).to_have_attribute("data-session-id", defective_id)
            expect(page.get_by_test_id("static-comparison")).to_have_count(1)
            assert f"session={defective_id}" in page.url

            # 2. Manual selection syncs URL hash and persists across reload + reconnect.
            selector = page.get_by_label("Observation report", exact=True)
            selector.select_option(clean_id)
            expect(detail).to_have_attribute("data-session-id", clean_id)
            assert f"session={clean_id}" in page.url

            page.reload(wait_until="domcontentloaded")
            page.get_by_label("Operator token").fill(TOKEN)
            page.get_by_role("button", name="Connect", exact=True).click()
            expect(detail).to_have_count(1)
            expect(detail).to_have_attribute("data-session-id", clean_id)
            assert not page.evaluate("localStorage.length || sessionStorage.length")
            assert TOKEN not in page.url

            # 3. Missing session ID shows explicit error and NEVER silently substitutes another report.
            missing_id = str(uuid4())
            page.goto("about:blank")
            login(page, f"{BASE}/#page=reports&project={pid}&env={eid}&tab=static&session={missing_id}")
            expect(page.get_by_test_id("static-report-missing")).to_be_visible()
            expect(page.get_by_test_id("static-report-detail")).to_have_count(0)
            expect(page.get_by_test_id("static-comparison")).to_have_count(0)

            # 4. Requested session outside the 50-item list is fetched directly via detail endpoint.
            list_url = f"{BASE}/api/v1/projects/{pid}/environments/{eid}/static-reports?limit=50"
            real_list = api(f"/projects/{pid}/environments/{eid}/static-reports?limit=50")
            only_defective = {"items": [i for i in real_list["items"] if i["session_id"] == defective_id]}

            def omit_clean(route):
                route.fulfill(status=200, content_type="application/json", body=json.dumps(only_defective))

            page.route(list_url, omit_clean)
            page.goto("about:blank")
            login(page, f"{BASE}/#page=reports&project={pid}&env={eid}&tab=static&session={clean_id}")
            expect(page.get_by_test_id("static-report-detail")).to_have_count(1)
            expect(page.get_by_test_id("static-report-detail")).to_have_attribute("data-session-id", clean_id)
            table = page.get_by_role("table", name="Observed pages", exact=True)
            expect(table.get_by_role("row").filter(has=page.get_by_role("cell", name="/orders", exact=True)).get_by_role("cell").nth(1)).to_have_text("200")
            page.unroute(list_url, omit_clean)

            ctx.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()


def test_rev004_error_sanitization_allowlist():
    secret_canary = "ghp_9f8a7b6c5d4e3f2a1b0c"
    internal_path = "/srv/private/internal_keys.pem"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            ctx, page, external, errors = new_page(browser)
            login(page)
            nav(page, "Projects")
            expect(page.get_by_role("button", name="+ New project", exact=True)).to_be_enabled()

            def leak_detail(route):
                if route.request.method == "POST":
                    route.fulfill(
                        status=422,
                        content_type="application/json",
                        body=json.dumps({"detail": f"Unhandled failure {secret_canary} at {internal_path}"}),
                    )
                else:
                    route.continue_()

            page.route(BASE + "/api/v1/projects", leak_detail)
            page.get_by_role("button", name="+ New project", exact=True).click()
            page.get_by_label("New project name").fill("Sanitize Check")
            page.get_by_role("button", name="Create project", exact=True).click()
            alert = page.get_by_role("alert")
            expect(alert).to_contain_text("Validation failed (HTTP 422)")
            alert_text = alert.inner_text()
            assert secret_canary not in alert_text
            assert internal_path not in alert_text
            assert "Unhandled failure" not in alert_text
            page.unroute(BASE + "/api/v1/projects", leak_detail)

            ctx.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()


def test_ux_remediation_5_resolutions_and_bug_fixes():
    pid, eid = lab_scope()
    resolutions = [(1920, 1080), (1440, 900), (1366, 768), (1024, 768), (768, 1024), (390, 844)]
    pages_to_check = ["Overview", "Environments", "Test runs", "Reports", "API testing", "Settings"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            # 1. Mobile drawer (BUG-001) + collapsible topbar scope bar at 390x844
            mctx, mp, external, errors = new_page(browser, 390, 844)
            login(mp)
            nav(mp, "Overview")
            expect(mp.locator("h1")).to_be_visible()
            h1_expanded = mp.locator("h1").bounding_box()
            assert h1_expanded is not None and h1_expanded["y"] < 380, h1_expanded
            mp.get_by_test_id("scope-bar-toggle").click()
            expect(mp.get_by_test_id("topbar-scope-panel")).to_have_count(0)
            h1_collapsed = mp.locator("h1").bounding_box()
            assert h1_collapsed is not None and h1_collapsed["y"] < 230, h1_collapsed
            assert mp.locator("#main-sidebar.open").count() == 0
            mp.locator("button.menu-toggle").click()
            expect(mp.locator("#main-sidebar.open")).to_have_count(1)
            mp.keyboard.press("Escape")
            expect(mp.locator("#main-sidebar.open")).to_have_count(0)
            assert mp.evaluate("document.activeElement?.classList.contains('menu-toggle') ?? false")
            mp.locator("button.menu-toggle").click()
            mp.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Environments", exact=True).click()
            expect(mp.locator("#main-sidebar.open")).to_have_count(0)
            mctx.close()
            assert not errors, errors
            assert not external, external

            # 2. All 6 resolutions: 0 overflow, 0 low-contrast, sidebar >= 4.5:1 @ >= 11px, touch target >= 44px, HTTP badges
            for w, h in resolutions:
                ctx, p, external, errors = new_page(browser, w, h)
                login(p)
                p.get_by_label("Project", exact=True).select_option(pid)
                expect(p.locator(f'#environment option[value="{eid}"]')).to_be_attached()
                p.get_by_label("Environment", exact=True).select_option(eid)
                for pg in pages_to_check:
                    nav(p, pg)
                    if pg == "Environments":
                        expect(p.get_by_test_id("lab-runs")).to_be_visible()
                        expect(p.get_by_test_id("target-config")).to_be_visible()
                        if w == 1440:
                            box = p.locator("[data-testid='lab-runs'] label.target-confirm-touch").bounding_box()
                            assert box is not None and box["height"] >= 44 and box["width"] >= 44, box
                            tbox = p.get_by_test_id("target-config").bounding_box()
                            lbox = p.get_by_test_id("lab-runs").bounding_box()
                            assert tbox and lbox and tbox["y"] < lbox["y"], (tbox, lbox)
                            assert abs(tbox["width"] - lbox["width"]) < 4 and tbox["width"] > 900, (tbox, lbox)
                            assert p.locator(".env-limits-bar .limit-chip").count() == 4
                            ver_box = p.locator(".lab-version-field").bounding_box()
                            btn_box = p.locator(".lab-launch-btn").bounding_box()
                            assert ver_box and btn_box and abs((ver_box["y"] + ver_box["height"]) - (btn_box["y"] + btn_box["height"])) < 12, (ver_box, btn_box)
                    elif pg == "Reports":
                        p.get_by_role("navigation", name="Report type").get_by_role("button", name="Static observations", exact=True).click()
                        expect(p.get_by_test_id("static-report-detail")).to_be_visible()
                        if w == 1440:
                            badges = p.locator("table[aria-label='Observed pages'] .http-badge").evaluate_all(
                                "els => els.map(e => e.className + ':' + e.textContent)"
                            )
                            assert any("http-2xx:200" in b for b in badges), badges
                    m = p.evaluate(JS_UX_METRICS)
                    assert not m["overflowX"], (w, h, pg, m)
                    assert m["lowContrastCount"] == 0, (w, h, pg, m["lowContrast"])
                    if w >= 768:
                        for cap in m["navCaptions"]:
                            assert cap["ratio"] >= 4.5 and cap["fs"] >= 11, (w, h, pg, cap)
                ctx.close()
                assert not errors, errors
                assert not external, external
        finally:
            browser.close()


def test_topbar_redesign_controls_and_accessibility():
    pid, eid = lab_scope()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            ctx, page, external, errors = new_page(browser, 1440, 900)
            login(page)

            # 1. Sticky topbar, isolation indicator, real API connected state, and >=44px touch targets.
            expect(page.get_by_test_id("isolation-badge")).to_be_visible()
            status_pill = page.get_by_test_id("api-connection-status")
            expect(status_pill).to_have_attribute("data-state", "connected")
            assert page.evaluate("getComputedStyle(document.querySelector('header.topbar')).position") == "sticky"
            for testid in ("project-picker-trigger", "environment-picker-trigger", "operator-menu-trigger"):
                box = page.get_by_test_id(testid).bounding_box()
                assert box is not None and box["height"] >= 44 and box["width"] >= 44, (testid, box)

            # 2. Custom Project picker with search, keyboard navigation, and Escape focus restore.
            proj_trigger = page.get_by_test_id("project-picker-trigger")
            proj_trigger.click()
            expect(page.get_by_test_id("project-picker-menu")).to_be_visible()
            search = page.get_by_label("Search projects", exact=True)
            expect(search).to_be_focused()
            search.fill("Focused backup")
            proj_menu = page.get_by_test_id("project-picker-menu")
            expect(proj_menu.get_by_role("option")).to_have_count(1)
            proj_menu.get_by_role("option", name="Focused backup fixture").click()
            expect(page.get_by_test_id("active-project-label")).to_have_text("Focused backup fixture")
            expect(page).to_have_url(re.compile(rf"project={re.escape(pid)}"))

            # Escape closes project picker and returns focus to trigger.
            proj_trigger.click()
            expect(proj_menu).to_be_visible()
            page.keyboard.press("Escape")
            expect(proj_menu).to_have_count(0)
            expect(proj_trigger).to_be_focused()

            # 3. Custom Environment picker selects Northstar Audit and All environments.
            env_trigger = page.get_by_test_id("environment-picker-trigger")
            expect(page.locator(f'#environment option[value="{eid}"]')).to_be_attached()
            env_trigger.click()
            env_menu = page.get_by_test_id("environment-picker-menu")
            expect(env_menu).to_be_visible()
            env_menu.get_by_role("option", name=LAB_ENV_NAME).click()
            expect(page.get_by_test_id("active-environment-label")).to_have_text(LAB_ENV_NAME)
            expect(page).to_have_url(re.compile(rf"env={re.escape(eid)}"))

            env_trigger.click()
            expect(env_menu.locator('[aria-selected="true"]')).to_contain_text(LAB_ENV_NAME)
            page.keyboard.press("Escape")
            expect(env_menu).to_have_count(0)
            expect(env_trigger).to_be_focused()

            # 4. Real API connection indicator reflects actual poll failure (503 -> retrying -> connected).
            def fail_projects(route):
                route.fulfill(status=503, content_type="application/json", body='{"detail":"unavailable"}')

            page.route(BASE + "/api/v1/projects", fail_projects)
            expect(status_pill).to_have_attribute("data-state", "retrying", timeout=10000)
            page.unroute(BASE + "/api/v1/projects", fail_projects)
            expect(status_pill).to_have_attribute("data-state", "connected", timeout=10000)

            # 5. Operator menu: Settings navigation, Escape close, and Disconnect clears memory-only token.
            op_trigger = page.get_by_test_id("operator-menu-trigger")
            op_trigger.click()
            op_menu = page.get_by_test_id("operator-menu")
            expect(op_menu).to_be_visible()
            page.keyboard.press("Escape")
            expect(op_menu).to_have_count(0)
            expect(op_trigger).to_be_focused()

            op_trigger.click()
            op_menu.get_by_role("menuitem", name="Settings", exact=True).click()
            expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()

            op_trigger.click()
            op_menu.get_by_role("menuitem", name="Disconnect", exact=True).click()
            expect(page.get_by_label("Operator token")).to_be_visible()
            assert not page.evaluate("localStorage.length || sessionStorage.length")

            ctx.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
