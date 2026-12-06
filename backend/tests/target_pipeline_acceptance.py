"""Sandboxed browser consumes the supervised durable broker's fixture documents."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import socket
import time

import pytest
from playwright.sync_api import Error, sync_playwright
from qaforge.target_bridge import BridgeDenied, attach_static_routes, request_document
from target_pipeline_broker import IPC_PATH, ORIGIN, SCOPE
from qaforge.target_static_explorer import StaticState, explore_static


def test_durable_tls_browser_pipeline():
    assert {name for _, name in socket.if_nameindex()} == {"lo"}
    assert "QAFORGE_DB_PASSWORD" not in os.environ and "QAFORGE_API_TOKEN" not in os.environ
    assert not os.path.exists("/cert/key.pem")
    assert not os.path.exists("/connector/transport.sock") and not os.path.exists("/trust/cert.pem")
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
                responses = []
                def observe(response):
                    if SCOPE.matches(response.url, "GET"):
                        responses.append((response.url, response.status, set(response.headers)))
                page.on("response", observe)
                report = explore_static(page, SCOPE, start_path="/", max_pages=2, seconds=15)
                assert report.states == (StaticState("/", 200, "observed"), StaticState("/catalog", 404, "observed"))
                assert report.observed_links == (("/", "/catalog"),)
                assert report.stop_reason == "frontier_exhausted"
                assert [(url, status) for url, status, _ in responses] == [(ORIGIN+"/", 200), (ORIGIN+"/catalog", 404)]
                assert all(not {"set-cookie","x-fixture-private"} & headers for _, _, headers in responses)
                assert context.cookies() == []
                assert page.locator("h1").inner_text() == "Missing catalog"
                with pytest.raises(Error):
                    page.goto(ORIGIN+"/outside",timeout=3000)
                with pytest.raises(Error):
                    page.goto("https://other.example.com/",timeout=3000)
                # Even the direct IPC caller cannot obtain a third authorized document.
                with pytest.raises(BridgeDenied):
                    fetch(ORIGIN+"/")
                if os.environ.get("QAFORGE_CONTROLLED_REPORT") == "1":
                    # Serialize only the typed observation object after all browser assertions.
                    with Path("/tmp/static-observations.json").open("x", encoding="ascii") as output:
                        json.dump(asdict(report), output, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
            finally:
                context.close()
        finally:
            browser.close()
