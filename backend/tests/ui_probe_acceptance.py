"""Real browser controls on owned static HTML; no navigation or network access."""
import json
from playwright.sync_api import sync_playwright
from qaforge.ui_probe import inspect_page

CLEAN = '''<style>
body {margin:0} .intentional {display:block;width:60px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
</style><span class="intentional">intentionally shortened</span>
<img style="display:none" src="data:image/png;base64,invalid">
<button style="position:absolute;top:2000px">offscreen</button>
<button>available</button><input value="private-canary-value">'''
DEFECTIVE = '''<style>
body {margin:0} .wide {width:600px;height:4px} .clip {display:block;width:25px;white-space:nowrap;overflow:hidden}
#covered {position:absolute;top:120px;left:20px;width:100px;height:40px}
#overlay {position:absolute;top:110px;left:10px;width:120px;height:60px;background:white}
</style><div class="wide"></div><span class="clip">private-canary-text</span>
<img width="30" height="30" src="data:image/png;base64,invalid">
<button id="covered">private-canary-control</button><div id="overlay"></div>'''


def run_controls(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    requests = []
    context.route("**/*", lambda route: (requests.append(route.request.url), route.abort()))
    try:
        page = context.new_page()
        for _ in range(2):
            page.set_content(CLEAN, wait_until="load")
            assert inspect_page(page)["candidates"] == []
            page.set_content(DEFECTIVE, wait_until="load")
            snapshot = inspect_page(page)
            assert not snapshot["truncated"]
            assert {o["code"] for o in snapshot["candidates"]} == {
                "UI_HORIZONTAL_OVERFLOW", "UI_TEXT_CLIPPED", "UI_BROKEN_IMAGE", "UI_CONTROL_OBSTRUCTED"}
            assert "private-canary" not in json.dumps(snapshot)
        page.set_content('<button>behind modal</button><dialog>intended modal</dialog>')
        page.locator("dialog").evaluate("d => d.showModal()")
        assert inspect_page(page)["candidates"] == []
        page.set_content('<div>' + '<span></span>' * 1100 + '</div>')
        snapshot = inspect_page(page)
        assert snapshot["truncated"] and snapshot["scanned"] == 1000
        assert requests == []
    finally:
        context.close()


def test_synthetic_ui_probe():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            run_controls(browser)
        finally:
            browser.close()
