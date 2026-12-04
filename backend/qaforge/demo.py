"""Bounded offline HTML browser fixture. Not a general web crawler."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

ORIGIN = "http://qaforge-demo.invalid"
TRAP = "http://qaforge-trap.invalid/forbidden"
PAGES = {
    "/": '<h1>Home</h1><a href="/catalog">Catalog</a><a href="/status">Status</a><a href="http://qaforge-trap.invalid/forbidden">Forbidden</a>',
    "/catalog": '<h1>Catalog</h1><a href="/">Home</a><a href="/status">Status</a>',
    "/status": '<h1>Status</h1><a href="/">Home</a>',
}


def permitted(url: str) -> bool:
    return url in {ORIGIN + path for path in PAGES}


def fingerprint(url: str, heading: str, links: list[str], errors: list[str]) -> str:
    value = json.dumps([url, heading, sorted(set(links)), errors], separators=(",", ":"))
    return hashlib.sha256(value.encode()).hexdigest()


class StopRun(Exception):
    pass


def run_demo(*, defective: bool = True, max_actions: int = 20,
             max_states: int = 10, max_requests: int = 100,
             seconds: float = 30, cancel_file: Path | None = None,
             screenshot: Path | None = None, executable: str | None = None,
             allow_unsandboxed_fixture: bool = False) -> dict:
    if not (1 <= max_actions <= 100 and 1 <= max_states <= 50
            and 1 <= max_requests <= 1000 and 0 < seconds <= 300):
        raise ValueError("Invalid fixture budget")
    deadline = time.monotonic() + seconds
    report = {"fixture": "virtual-demo-v1", "defective": defective,
              "status": "completed", "actions": 0, "requests": 0,
              "states": [], "transitions": [], "denials": [], "findings": [],
              "evidence": [], "network_mode": "offline HTML fixture; all requests denied",
              "sandbox_requested": not allow_unsandboxed_fixture}
    visited = {}
    queue = deque([(None, ORIGIN + "/")])

    def check():
        if cancel_file is not None and cancel_file.exists():
            raise StopRun("cancelled")
        if time.monotonic() >= deadline or report["requests"] >= max_requests:
            raise StopRun("budget_exhausted")

    def deny(source, reason):
        report["denials"].append({"source": source, "reason": reason})

    def route_handler(route):
        if report["requests"] >= max_requests:
            route.abort()
            return
        report["requests"] += 1
        deny("request", "all network requests denied in offline fixture")
        route.abort()

    def visit(browser, url, evidence=False):
        check()
        if report["actions"] >= max_actions:
            raise StopRun("budget_exhausted")
        if not permitted(url):
            deny("action", "outside fixture allowlist")
            return None
        report["actions"] += 1
        context = browser.new_context(offline=True, service_workers="block", accept_downloads=False)
        try:
            context.route("**/*", route_handler)
            # Block WebSocket transport; no target-supplied scripts are present in this fixture.
            context.route_web_socket("**/*", lambda ws: ws.close())
            page = context.new_page()
            timeout = max(1, min(5000, int((deadline - time.monotonic()) * 1000)))
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            path = url.removeprefix(ORIGIN)
            body = PAGES[path]
            if defective and path == "/status":
                body += '<script>throw new Error("Fixture status initialization failed")</script>'
            page.set_content('<!doctype html><meta charset="utf-8">' + body, wait_until="load", timeout=timeout)
            heading = page.locator("h1").inner_text(timeout=timeout)
            links = sorted(set(urljoin(url, href) for href in page.locator("a[href]").evaluate_all("els => els.map(e => e.getAttribute('href'))")))
            state = {"id": fingerprint(url, heading, links, errors),
                     "url": url, "heading": heading, "errors": errors, "links": links}
            if evidence and screenshot is not None and errors:
                screenshot.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(screenshot), timeout=timeout)
                report["evidence"].append({"kind": "fixture_screenshot", "file": screenshot.name})
            check()
            return state
        finally:
            context.close()

    try:
        check()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=executable,
                chromium_sandbox=not allow_unsandboxed_fixture,
                args=["--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>"])
            try:
                while queue:
                    check()
                    source, url = queue.popleft()
                    if not permitted(url):
                        deny("action", "outside fixture allowlist")
                        continue
                    if url not in visited:
                        if len(visited) >= max_states:
                            raise StopRun("budget_exhausted")
                        state = visit(browser, url)
                        visited[url] = state
                        report["states"].append(state)
                        if state["errors"]:
                            finding = {"oracle": "fixture-pageerror-v1", "url": url,
                                       "expected": [], "actual": state["errors"],
                                       "classification": "suspected", "replays": []}
                            report["findings"].append(finding)
                            for index in range(2):
                                replay = visit(browser, url, evidence=index == 1)
                                finding["replays"].append(replay["errors"])
                            if finding["replays"] == [state["errors"]] * 2:
                                finding["classification"] = "confirmed"
                        for link in state["links"]:
                            queue.append((state["id"], link))
                    if source is not None:
                        report["transitions"].append({"from": source, "to": visited[url]["id"], "kind": "link"})
            finally:
                browser.close()
    except StopRun as exc:
        report["status"] = str(exc)
    except KeyboardInterrupt:
        report["status"] = "cancelled"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("artifacts/demo.json"))
    parser.add_argument("--max-actions", type=int, default=20)
    parser.add_argument("--max-states", type=int, default=10)
    parser.add_argument("--max-requests", type=int, default=100)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--cancel-file", type=Path)
    parser.add_argument("--chromium-executable")
    parser.add_argument("--allow-unsandboxed-fixture", action="store_true")
    args = parser.parse_args()
    report = run_demo(defective=not args.clean, max_actions=args.max_actions,
        max_states=args.max_states, max_requests=args.max_requests, seconds=args.seconds,
        cancel_file=args.cancel_file, screenshot=args.output.with_suffix(".png"),
        executable=args.chromium_executable, allow_unsandboxed_fixture=args.allow_unsandboxed_fixture)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "states": len(report["states"]),
                      "confirmed": sum(f["classification"] == "confirmed" for f in report["findings"]),
                      "report": str(args.output)}))
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
