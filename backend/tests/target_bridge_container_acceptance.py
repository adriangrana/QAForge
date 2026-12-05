"""Two-container acceptance only. Static broker has no external transport.

The host creates a private Unix-socket volume and an internal-only broker
network. The browser container has --network none and shares only that volume.
"""
import ipaddress
import os
import socket
import sys
import time

import pytest
from playwright.sync_api import Error, sync_playwright
from qaforge.target_bridge import BridgeDenied, Document, attach_static_routes, request_document, serve_connection
from qaforge.target_scope import ProposedReadScope

ORIGIN = "https://example.com"
SCOPE = ProposedReadScope(ORIGIN, ("/", "/catalog"))
PATH = "/ipc/bridge.sock"
CANARY_PORT = 18089


def serve_fixture():
    calls = []

    def fetch(url):
        calls.append(url)
        if url == ORIGIN + "/":
            return Document(200, b'<h1>Home</h1><a href="/catalog">Catalog</a><script>document.body.innerText="BAD"</script><img src="https://other.example.com/secret">')
        return Document(404, b'<h1>Missing catalog</h1><a href="/outside">Outside</a>')

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as canary:
        canary.bind(("0.0.0.0", CANARY_PORT))
        canary.listen(2)
        with socket.create_connection(("127.0.0.1", CANARY_PORT), timeout=2):
            peer, _ = canary.accept()
            peer.close()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(PATH)
            os.chmod(PATH, 0o600)
            listener.listen(2)
            deadline = time.monotonic() + 40
            # One rejected direct request and two approved browser documents.
            for _ in range(3):
                listener.settimeout(max(0.1, deadline - time.monotonic()))
                client, _ = listener.accept()
                with client:
                    serve_connection(client, fetch, scope=SCOPE, deadline=min(deadline, time.monotonic()+3))
    assert calls == [ORIGIN + "/", ORIGIN + "/catalog"]
    print("Fixture broker served exactly two approved documents", flush=True)


def test_separate_container_static_bridge():
    address = ipaddress.IPv4Address(os.environ["QAFORGE_BRIDGE_CANARY"])
    assert address.is_private and not address.is_loopback and not address.is_link_local
    assert {name for _, name in socket.if_nameindex()} == {"lo"}, "Browser must have no network interface except loopback"
    with pytest.raises(OSError):
        with socket.create_connection((str(address), CANARY_PORT), timeout=1):
            pass
    with pytest.raises(BridgeDenied):
        request_document(PATH, ORIGIN + "/outside", deadline=time.monotonic()+3)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(java_script_enabled=False, service_workers="block")
            try:
                page = context.new_page()
                attach_static_routes(context, page, lambda url: request_document(PATH, url, deadline=time.monotonic()+3), SCOPE)
                assert page.goto(ORIGIN + "/", wait_until="load", timeout=5000).status == 200
                assert page.locator("h1").inner_text() == "Home"
                with page.expect_navigation(timeout=5000) as navigation:
                    page.get_by_role("link", name="Catalog").click(timeout=5000)
                assert navigation.value.status == 404
                assert page.locator("h1").inner_text() == "Missing catalog"
                with pytest.raises(Error):
                    page.goto(ORIGIN + "/outside", timeout=3000)
                with pytest.raises(Error):
                    page.goto("https://other.example.com/", timeout=3000)
            finally:
                context.close()
        finally:
            browser.close()


if __name__ == "__main__":
    if sys.argv[1:] != ["--broker"]:
        raise SystemExit("Fixture broker mode required")
    serve_fixture()
