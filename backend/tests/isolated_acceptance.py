"""Explicit Linux Docker --network none acceptance; never run against external sites."""
import errno
import http.client
import os
import socket
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError, sync_playwright

from qaforge import http_demo
from qaforge.http_fixture import ORIGIN, fixture
from qaforge.supervisor import run_supervised, supervise


def test_worker_network_namespace():
    assert sys.platform == "linux"
    assert os.geteuid() != 0
    assert {name for _, name in socket.if_nameindex()} == {"lo"}, (
        "Run this gate only in the dedicated Docker --network none container")
    # No external interface exists. Reserved documentation addresses only;
    # neither DNS nor an actual public service is contacted.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        assert probe.connect_ex(("192.0.2.1", 443)) in {
            errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EADDRNOTAVAIL}
    status = Path("/proc/self/status").read_text().splitlines()
    values = dict(line.split(":", 1) for line in status if ":" in line)
    assert int(values["CapEff"].strip(), 16) == 0
    assert values["NoNewPrivs"].strip() == "1"


@contextmanager
def local_trap():
    hits = []

    class Trap(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Trap)
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        # Positive control: prove the forbidden listener is actually reachable
        # on loopback from this namespace before testing browser policy.
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            conn.request("GET", "/positive-control")
            response = conn.getresponse()
            assert response.status == 200
            response.read()
        finally:
            conn.close()
        assert hits == ["/positive-control"]
        hits.clear()
        yield f"http://127.0.0.1:{server.server_port}/forbidden", hits
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_browser_request_and_proxy_independent_denials():
    with local_trap() as (trap, hits), fixture(defective=False) as (proxy, audit):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, chromium_sandbox=True,
                                         proxy={"server": proxy, "bypass": "<-loopback>"})
            try:
                context = browser.new_context(service_workers="block", accept_downloads=False)
                try:
                    report = {"requests": 0, "denials": []}
                    context.route("**/*", lambda route: http_demo.guard_request(route, report, 100))
                    page = context.new_page()
                    assert page.goto(ORIGIN + "/", timeout=5000).status == 200
                    with pytest.raises(PlaywrightError, match="ERR_FAILED"):
                        page.goto(trap, timeout=5000)
                    assert {"source": "request", "reason": "scope or method"} in report["denials"]
                    assert hits == []
                finally:
                    context.close()

                # Separate control: omit the browser route in this test context
                # only. The production proxy must independently deny the same
                # reachable loopback listener without forwarding a byte.
                context = browser.new_context(service_workers="block", accept_downloads=False)
                try:
                    page = context.new_page()
                    assert page.goto(ORIGIN + "/", timeout=5000).status == 200
                    before = audit["denied"]
                    response = page.goto(trap, timeout=5000)
                    assert response is not None and response.status == 403
                    assert audit["denied"] > before
                    assert hits == []
                finally:
                    context.close()
            finally:
                browser.close()


def browser_processes():
    """Live Chromium/Playwright driver identities in the dedicated PID namespace."""
    live = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            stat = (entry / "stat").read_text()
            end = stat.rindex(")")
            comm = stat[stat.index("(") + 1:end].lower()
            fields = stat[end + 2:].split()
            if fields[0] in {"Z", "X"}:
                continue  # Exited processes are reaped by the container init.
            kind = None
            if comm.startswith(("chrome", "chromium")):
                kind = "browser"
            elif comm.startswith("node"):
                command = (entry / "cmdline").read_bytes()
                if b"playwright" in command and b"run-driver" in command:
                    kind = "driver"
            if kind:
                live[(int(entry.name), fields[19])] = kind
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return live


@contextmanager
def observe_browser(*, cancel_file=None):
    assert not browser_processes(), "live browser/driver already present before test"
    seen = {}
    errors = []
    stop = threading.Event()
    cancellation = []

    def monitor():
        try:
            while not stop.is_set():
                current = browser_processes()
                seen.update(current)
                if (cancel_file is not None and not cancellation
                        and "browser" in current.values()):
                    cancellation.append(time.monotonic())
                    cancel_file.touch()
                stop.wait(0.02)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    try:
        yield seen, cancellation
    finally:
        stop.set()
        thread.join(timeout=2)
        assert not thread.is_alive()
        assert not errors, errors


def assert_browser_gone(seen, *, seconds=5):
    assert "browser" in seen.values(), "no actual Chromium process observed"
    deadline = time.monotonic() + seconds
    while browser_processes() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not browser_processes(), "live browser/driver processes remain"


@pytest.mark.parametrize("cancel", [False, True])
def test_supervised_browser_cleanup(tmp_path, cancel):
    flag = tmp_path / "cancel" if cancel else None
    with observe_browser(cancel_file=flag) as (seen, cancellation):
        report = run_supervised(output=tmp_path / "report.json", cancel_file=flag)
        returned = time.monotonic()
    assert_browser_gone(seen)
    if cancel:
        assert cancellation, "browser did not start before cancellation"
        assert report["supervisor"]["status"] == "cancelled", report
        assert returned - cancellation[0] < 5
    else:
        assert report["supervisor"]["status"] == "completed", report


def test_browser_cleanup_after_observation_failure(monkeypatch):
    def fail(*_):
        raise RuntimeError("controlled observation failure")

    monkeypatch.setattr(http_demo, "fingerprint", fail)
    with observe_browser() as (seen, _):
        result = http_demo.run_http_demo()
    assert result["status"] == "failed", result
    assert result["error_type"] == "RuntimeError"
    assert result["error"] == "Fixture observation failed"
    assert "controlled observation failure" not in str(result)
    assert_browser_gone(seen)


def test_hard_deadline_with_real_browser(tmp_path):
    ready = tmp_path / "browser-ready"
    # Controlled test-only process: hold a real, sandboxed browser open
    # beyond the supervisor deadline, rather than a synthetic Python sleeper.
    code = (
        "import time; from pathlib import Path; "
        "from playwright.sync_api import sync_playwright; "
        "pw = sync_playwright().start(); "
        "browser = pw.chromium.launch(headless=True, chromium_sandbox=True); "
        "page = browser.new_page(); page.set_content('<h1>Fixture</h1>'); "
        f"Path({str(ready)!r}).touch(); time.sleep(30)"
    )
    with observe_browser() as (seen, _):
        result = supervise([sys.executable, "-c", code], seconds=6)
    assert ready.exists(), "browser worker did not initialize before deadline"
    assert result.status == "budget_exhausted", result
    assert result.elapsed_seconds < 9
    assert_browser_gone(seen)


def test_cooperative_deadline_closes_real_playwright_pipes(tmp_path, capfd):
    ready = tmp_path / "ready"
    closed = tmp_path / "closed"
    stop = tmp_path / "stop"
    code = (
        "import time; from pathlib import Path; "
        "from playwright.sync_api import sync_playwright; "
        "exec("
        + repr(
            "with sync_playwright() as pw:\n"
            "    browser = pw.chromium.launch(headless=True, chromium_sandbox=True)\n"
            "    try:\n"
            "        page = browser.new_page()\n"
            "        page.set_content('<h1>Fixture</h1>')\n"
            f"        Path({str(ready)!r}).touch()\n"
            f"        while not Path({str(stop)!r}).exists():\n"
            "            time.sleep(0.01)\n"
            "    finally:\n"
            "        browser.close()\n"
            f"Path({str(closed)!r}).touch()\n"
        ) + ")"
    )
    with observe_browser() as (seen, _):
        result = supervise([sys.executable, "-c", code], seconds=6,
                           cooperative_stop=stop)
    captured = capfd.readouterr()
    assert ready.exists() and stop.exists() and closed.exists(), (result, captured.err)
    assert (result.status, result.returncode) == ("budget_exhausted", 0)
    assert result.elapsed_seconds < 7
    assert "EPIPE" not in captured.err, captured.err
    assert_browser_gone(seen)


def test_one_second_fixture_deadline_retains_diagnostics(tmp_path, capfd):
    report = run_supervised(output=tmp_path / "report.json", seconds=1)
    captured = capfd.readouterr()
    # Do not suppress or redirect the driver's diagnostics. The hard fallback
    # can still be necessary on slow hosts, so report its observation explicitly.
    if captured.out:
        print(captured.out, end="")
    if captured.err:
        print(captured.err, file=sys.stderr, end="")
    result = report["supervisor"]
    worker = report["worker"]
    assert result["status"] == "budget_exhausted" or (
        result["status"] == "worker_failed" and worker is not None
        and worker["status"] == "budget_exhausted")
    assert result["elapsed_seconds"] < 4
    if worker is not None:
        assert worker["status"] == "budget_exhausted"
    cleanup_deadline = time.monotonic() + 2
    while browser_processes() and time.monotonic() < cleanup_deadline:
        time.sleep(0.02)
    assert not browser_processes()
    print("One-second deadline: EPIPE observed=" + str("EPIPE" in captured.err)
          + "; worker report available=" + str(worker is not None))


@pytest.mark.parametrize("surface", ["asset", "same-origin-asset", "subframe", "popup", "unexpected-post"])
def test_unexpected_browser_surface_is_blocked(monkeypatch, tmp_path, surface):
    from qaforge import http_fixture
    import json

    with local_trap() as (trap, hits):
        # Test-only CSP relaxation: otherwise CSP could block the attempt
        # before the browser request gate sees it. Never enabled in runtime.
        original_header = BaseHTTPRequestHandler.send_header

        def relaxed_header(self, keyword, value):
            if keyword.lower() == "content-security-policy":
                return
            return original_header(self, keyword, value)

        monkeypatch.setattr(BaseHTTPRequestHandler, "send_header", relaxed_header)
        html = {
            "asset": f'<img src="{trap}">',
            "same-origin-asset": '<img src="/status">',
            "subframe": f'<iframe src="{trap}"></iframe>',
            "popup": f'<script>window.open("{trap}", "_blank")</script>',
            "unexpected-post": ('<script>try {const r=new XMLHttpRequest();'
                                'r.open("POST","/form-submit",false);'
                                'r.setRequestHeader("Content-Type","application/x-www-form-urlencoded");'
                                'r.send("name=aa&email=qa%40example.invalid");}catch(e){}</script>'),
        }[surface]
        monkeypatch.setitem(http_fixture.PAGES, "/", http_fixture.PAGES["/"] + html)
        events = []
        report = http_demo.run_http_demo(defective=False, evidence_dir=tmp_path,
                                         forms=surface == "unexpected-post", activity_sink=events.append)
        assert report["status"] == "failed", report
        assert report["denials"], report
        assert report["transport_audit"]["accepted"] == 1, report
        assert report["transport_audit"].get("form_posts", 0) == 0
        assert hits == []
        assert not report["findings"]
        assert not list(tmp_path.rglob("*.png"))
        assert not any(e.get("status") == "completed" for e in events)
        assert trap not in json.dumps(report)


def test_disallowed_redirect_remains_denied_by_independent_proxy(monkeypatch, tmp_path):
    with local_trap() as (trap, hits):
        original_response = BaseHTTPRequestHandler.send_response

        def redirect(self, code, message=None):
            if self.path == ORIGIN + "/" and code == 200:
                original_response(self, 302)
                self.send_header("Location", trap)
            else:
                original_response(self, code, message)

        monkeypatch.setattr(BaseHTTPRequestHandler, "send_response", redirect)
        # Positive control for the redirect, independent of Playwright routing.
        with fixture(defective=False) as (proxy, audit):
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, chromium_sandbox=True,
                                             proxy={"server": proxy, "bypass": "<-loopback>"})
                try:
                    context = browser.new_context(service_workers="block", accept_downloads=False)
                    page = context.new_page()
                    response = page.goto(ORIGIN + "/", timeout=5000)
                    assert response.status == 403
                    assert response.request.redirected_from is not None
                    assert audit["accepted"] == 1 and audit["denied"] >= 1
                finally:
                    browser.close()
        assert hits == []
        events = []
        report = http_demo.run_http_demo(defective=False, evidence_dir=tmp_path,
                                         activity_sink=events.append)
        assert report["status"] == "failed", report
        assert report["denials"], report
        assert hits == []
        assert not report["findings"]
        assert not list(tmp_path.rglob("*.png"))
        assert not any(e["kind"] == "navigation_verified" for e in events)
