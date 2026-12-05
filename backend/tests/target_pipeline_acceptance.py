"""Sandboxed browser consumes the supervised durable broker's fixture documents."""
import os
import socket
import time

import pytest
from playwright.sync_api import Error, sync_playwright
from qaforge.target_bridge import BridgeDenied, attach_static_routes, request_document
from target_pipeline_broker import IPC_PATH, ORIGIN, SCOPE


def test_durable_tls_browser_pipeline():
    assert {name for _, name in socket.if_nameindex()} == {"lo"}
    assert "QAFORGE_DB_PASSWORD" not in os.environ and "QAFORGE_API_TOKEN" not in os.environ
    assert not os.path.exists("/cert/key.pem")
    def fetch(url):
        return request_document(IPC_PATH, url, deadline=time.monotonic()+5)
    with pytest.raises(BridgeDenied):
        fetch(ORIGIN+"/outside")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(java_script_enabled=False, service_workers="block")
            try:
                page = context.new_page()
                attach_static_routes(context, page, fetch, SCOPE)
                response = page.goto(ORIGIN+"/", wait_until="load", timeout=6000)
                assert response.status == 200 and page.locator("h1").inner_text() == "Home"
                assert not {"set-cookie","x-fixture-private"} & response.headers.keys()
                assert context.cookies() == []
                with page.expect_navigation(timeout=6000) as navigation:
                    page.get_by_role("link",name="Catalog").click(timeout=6000)
                assert navigation.value.status == 404
                assert page.locator("h1").inner_text() == "Missing catalog"
                assert not {"set-cookie","x-fixture-private"} & navigation.value.headers.keys()
                with pytest.raises(Error):
                    page.goto(ORIGIN+"/outside",timeout=3000)
                with pytest.raises(Error):
                    page.goto("https://other.example.com/",timeout=3000)
                # Even the direct IPC caller cannot obtain a third authorized document.
                with pytest.raises(BridgeDenied):
                    fetch(ORIGIN+"/")
            finally:
                context.close()
        finally:
            browser.close()
