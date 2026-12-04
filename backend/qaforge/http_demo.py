"""Real browser HTTP navigation against the fixed, non-forwarding fixture."""
import argparse
import hashlib
import json
import math
import tempfile
import time
from collections import deque
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError, sync_playwright

from .demo import StopRun, fingerprint
from .activity import Activity, stdout_event
from .form_runner import run_forms
from .form_contract import FIELDS, generate_cases
from .http_fixture import ORIGIN, allowed, fixture
from .semantic import DIALOG_URL, SEMANTIC_VERSION, inspect_dialog, transition
from .frontier import snapshot
from .browser_policy import NavigationGate, safe_anchor
from .observation_policy import (VERSION as OBSERVATION_VERSION, page_error,
                                 require_known_errors, heading_for, scoped_links,
                                 error_summary, approved_evidence_document)


def guard_request(route, report, max_requests):
    """Enforce the HTTP fixture request policy independently of action planning."""
    if report["requests"] >= max_requests:
        route.abort()
        return
    report["requests"] += 1
    request = route.request
    if request.method != "GET" or not allowed(request.url):
        report["denials"].append({"source": "request", "reason": "scope or method"})
        route.abort()
    else:
        route.continue_()


def run_http_demo(*, defective=True, max_actions=60, max_states=10,
                  max_requests=100, seconds=45, cancel_file=None,
                  executable=None, allow_unsandboxed_fixture=False, evidence_dir=None, replay_path=None, activity_sink=None, forms=False, form_replay=None,
                  deadline_monotonic=None):
    if not (1 <= max_actions <= 100 and 1 <= max_states <= 50 and
            1 <= max_requests <= 1000 and 0 < seconds <= 300):
        raise ValueError("Invalid fixture budget")
    if replay_path is not None and (
            not 1 <= len(replay_path) <= 7
            or not all(isinstance(p, str) and allowed(p) for p in replay_path)
            or replay_path[-1] not in {ORIGIN + "/broken", ORIGIN + "/status"}
            or allow_unsandboxed_fixture):
        raise ValueError("Invalid fixture replay path")
    if forms and (replay_path is not None or allow_unsandboxed_fixture):
        raise ValueError("Forms require the sandboxed full fixture run")
    if form_replay is not None and (not forms or replay_path is not None
            or form_replay not in {case["id"] for case in generate_cases(FIELDS)}):
        raise ValueError("Invalid form replay")
    if deadline_monotonic is not None and not math.isfinite(deadline_monotonic):
        raise ValueError("Invalid absolute deadline")
    deadline = time.monotonic() + seconds
    if deadline_monotonic is not None:
        deadline = min(deadline, deadline_monotonic)
    report = {"fixture": "http-demo-v1", "defective": defective,
              "sandbox_requested": not allow_unsandboxed_fixture,
              "status": "completed", "actions": 0,
              "requests": 0, "states": [], "transitions": [], "denials": [],
              "findings": [], "transport": "fixed non-forwarding HTTP fixture"}
    report["observation_policy"] = OBSERVATION_VERSION
    if replay_path is None and form_replay is None:
        report["semantic_version"] = SEMANTIC_VERSION
    activity = Activity(activity_sink)

    def emit(kind, **fields):
        activity.emit(kind, report['actions'], **fields)

    evidence_run = None
    visited = {}
    queue = deque([(None, ())])
    active = None
    dialog_pending = False
    audit = None

    def transport_limited():
        return audit is not None and any(audit.get(k, 0) for k in (
            "budget_denied", "rate_denied", "connection_denied"))

    def check():
        if time.monotonic() >= deadline:
            raise StopRun("budget_exhausted")
        if cancel_file is not None and cancel_file.exists():
            raise StopRun("cancelled")
        if transport_limited():
            raise StopRun("budget_exhausted")
        if audit is not None and audit.get("transport_failed"):
            raise RuntimeError("Fixture transport failed")

    def step():
        check()
        if report["actions"] >= max_actions:
            raise StopRun("budget_exhausted")
        report["actions"] += 1
        return max(1, min(5000, int((deadline - time.monotonic()) * 1000)))


    def visit(browser, path, capture_state=None, on_state=None):
        nonlocal dialog_pending
        check()
        context = browser.new_context(service_workers="block", accept_downloads=False)
        try:
            semantic_active = False
            page = context.new_page()
            gate = NavigationGate(page, report, max_requests)

            def route_guard(route):
                gate.route(route, allowed_request=lambda r: not semantic_active and r.method == "GET" and allowed(r.url),
                           reason="semantic action is network-free" if semantic_active else "scope or method")

            context.route("**/*", route_guard)
            context.route_web_socket("**/*", gate.websocket)
            errors = []
            responses = []
            page.on("pageerror", lambda e: errors.append(page_error(e)))
            page.on("response", lambda r: responses.append((r.url, r.status)) if r.request.is_navigation_request() else None)
            timeout = step()
            gate.arm(ORIGIN + "/")
            emit("navigation_started", url=ORIGIN + "/")
            page.goto(ORIGIN + "/", wait_until="load", timeout=timeout)
            check()
            gate.verify(ORIGIN + "/")
            if responses and responses[-1][0] == ORIGIN + "/" and page.url == ORIGIN + "/":
                emit("navigation_verified", url=page.url, http_status=responses[-1][1])
            for target in path:
                check()
                if not allowed(target):
                    raise RuntimeError("Invalid replay path")
                matches = page.locator("a[href]").evaluate_all("els => els.map(e => e.href)")
                if matches.count(target) != 1:
                    raise RuntimeError("Replay locator missing or ambiguous")
                link = page.locator("a[href]").nth(matches.index(target))
                if not safe_anchor(link):
                    report["denials"].append({"source": "action", "reason": "unapproved link omitted"})
                    raise RuntimeError("Unapproved navigation control")
                require_known_errors(errors)
                errors.clear()
                responses.clear()
                timeout = step()
                gate.arm(target)
                emit("navigation_started", url=target)
                link.click(timeout=timeout)
                page.wait_for_load_state("load", timeout=max(1, min(5000, int((deadline-time.monotonic())*1000))))
                check()
                gate.verify(target)
                if responses and responses[-1][0] == target:
                    emit("navigation_verified", url=target, http_status=responses[-1][1])
            check()
            gate.check()
            if not allowed(page.url) or not responses or responses[-1][0] != page.url:
                raise RuntimeError("Missing scoped navigation response")
            status = responses[-1][1]
            require_known_errors(errors)
            heading = heading_for(page.url, page.locator("h1").inner_text(timeout=1000))
            links, denied_links = scoped_links(page.url, page.locator("a[href]").evaluate_all("els => els.map(e => e.getAttribute('href'))"))
            if denied_links:
                report["denials"].append({"source": "action", "reason": "unapproved link omitted"})
            signals = []
            if status >= 400:
                signals.append(f"HTTP {status}")
            signals.extend(errors)
            state = {"id": fingerprint(page.url, heading, links, signals), "url": page.url,
                     "heading": heading, "status": status, "links": links,
                     "signals": signals, "path": list(path)}
            if on_state is not None and on_state(state) and page.url == DIALOG_URL:
                if len(report["states"]) >= max_states:
                    raise StopRun("budget_exhausted")
                semantic_active = True

                def semantic_check():
                    check()
                    gate.check()

                modal = inspect_dialog(page, state, responses, errors, step, semantic_check, emit)
                report["states"].append(modal)
                report["transitions"].append(transition(state, modal))
                dialog_pending = False
                emit("state_discovered", url=modal["url"])
            image = None
            omission = None
            if capture_state is not None and state == capture_state:
                check()
                try:
                    if approved_evidence_document(page, status):
                        image = page.screenshot(timeout=max(1, min(5000, int(
                            (deadline - time.monotonic()) * 1000))), animations="disabled")
                    else:
                        omission = "unapproved evidence document omitted"
                except PlaywrightError:
                    omission = "fixture screenshot capture failed"
                check()
            gate.finish()
            return state, image, omission
        finally:
            context.close()

    try:
        check()
        with fixture(defective=defective, max_requests=max_requests, forms=forms) as (proxy, audit):
            try:
                with sync_playwright() as pw:
                    check()
                    browser = pw.chromium.launch(headless=True, executable_path=executable,
                        timeout=max(1, min(30000, int((deadline-time.monotonic())*1000))),
                        chromium_sandbox=not allow_unsandboxed_fixture,
                        proxy={"server": proxy, "bypass": "<-loopback>"})
                    try:
                        if replay_path is not None:
                            report["replay_path"] = list(replay_path)
                            report["observations"] = []
                            for index in range(2):
                                emit("replay_started", url=replay_path[-1], attempt=index+1)
                                state, _, _ = visit(browser, replay_path)
                                report["observations"].append(state)
                                emit("replay_observed", url=state["url"], http_status=state["status"], attempt=index+1)
                            queue.clear()
                        if form_replay is not None:
                            queue.clear()
                        while queue:
                            check()
                            if report["requests"] >= max_requests:
                                raise StopRun("budget_exhausted")
                            active = queue.popleft()
                            source, path = active
                            target = path[-1] if path else ORIGIN + "/"
                            if target not in visited and len(report["states"]) >= max_states:
                                raise StopRun("budget_exhausted")
                            def record_state(state):
                                nonlocal active, dialog_pending
                                if source is not None:
                                    report["transitions"].append({"from": source, "to": state["id"],
                                                                  "kind": "verified_click", "path": list(path)})
                                if target in visited:
                                    if visited[target]["id"] != state["id"]:
                                        raise RuntimeError("State divergence in fixed fixture")
                                    active = None
                                    return False
                                visited[target] = state
                                report["states"].append(state)
                                # Register observed outgoing work before reproducing defects or
                                # trying a semantic action, either of which can exhaust a budget.
                                for link in state["links"]:
                                    if allowed(link):
                                        queue.append((state["id"], path + (link,)))
                                    else:
                                        report["denials"].append({"source": "action", "reason": "outside fixture allowlist"})
                                dialog_pending = target == DIALOG_URL
                                active = None
                                emit("state_discovered", url=state["url"], http_status=state["status"])
                                return True

                            is_new = target not in visited
                            state, _, _ = visit(browser, path, on_state=record_state)
                            if not is_new:
                                continue
                            if state["signals"]:
                                finding = {"url": target, "oracle": "fixture-navigation-v1", "expected": [],
                                           "actual": state["signals"], "classification": "suspected",
                                           "state_id": state["id"], "path": list(path),
                                           "http_status": state["status"], "replays": [],
                                           "replay_details": [], "evidence": [],
                                           "evidence_omission": "reproduction incomplete"}
                                report["findings"].append(finding)
                                emit("anomaly_detected", url=target, http_status=state["status"])
                                image = None
                                omission = None
                                for index in range(2):
                                    emit("replay_started", url=target, attempt=index+1)
                                    capture = state if index == 1 and evidence_dir is not None else None
                                    replay, image, omission = visit(browser, path, capture_state=capture)
                                    emit("replay_observed", url=replay["url"], http_status=replay["status"], attempt=index+1)
                                    finding["replays"].append(replay["signals"])
                                    finding["replay_details"].append({
                                        "state_id": replay["id"], "url": replay["url"],
                                        "path": replay["path"], "http_status": replay["status"],
                                        "signals": replay["signals"], "matches": replay == state})
                                if all(r["matches"] for r in finding["replay_details"]):
                                    finding["classification"] = "confirmed"
                                    emit("finding_confirmed", url=target, http_status=state["status"])
                                    finding["evidence_omission"] = omission or "evidence directory not requested"
                                    if image is not None:
                                        finding["evidence_omission"] = "fixture screenshot persistence failed"
                                        root = Path(evidence_dir)
                                        if evidence_run is None:
                                            root.mkdir(parents=True, exist_ok=True)
                                            evidence_run = Path(tempfile.mkdtemp(prefix="http-evidence-", dir=root))
                                        artifact = evidence_run / (state["id"] + ".png")
                                        artifact.write_bytes(image)
                                        finding["evidence"].append({
                                            "kind": "fixture_screenshot",
                                            "file": artifact.relative_to(root).as_posix(),
                                            "sha256": hashlib.sha256(image).hexdigest(),
                                            "bytes": len(image), "replay": 2})
                                        finding["evidence_omission"] = None
                                else:
                                    finding["evidence_omission"] = "reproduction diverged"
                                    emit("finding_diverged", url=target, http_status=state["status"])
                        if forms:
                            run_forms(browser, report, max_requests, step, check, emit, replay_case=form_replay, evidence_dir=evidence_dir)
                    finally:
                        browser.close()
            finally:
                report["transport_audit"] = dict(audit)
        check()
    except StopRun as exc:
        report["status"] = str(exc)
    except KeyboardInterrupt:
        report["status"] = "cancelled"
    except Exception as exc:
        report["status"] = ("budget_exhausted" if report["requests"] >= max_requests
                            or time.monotonic() >= deadline or transport_limited() else "failed")
        report["error_type"], report["error"] = error_summary(exc)
    if audit is not None:
        # All handlers have exited after fixture teardown. Do not claim a
        # completed run if any transport rejection arrived during cleanup.
        report["transport_audit"] = dict(audit)
        if report["status"] != "cancelled":
            if transport_limited():
                report["status"] = "budget_exhausted"
            elif audit.get("transport_failed"):
                report["status"] = "failed"
    if replay_path is None and form_replay is None:
        report["frontier"] = snapshot(report, queue, active, dialog_pending)
    emit("run_finished", status=report["status"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--activity", action="store_true")
    parser.add_argument("--forms", action="store_true")
    parser.add_argument("--form-replay")
    parser.add_argument("--replay-step", action="append")
    parser.add_argument("--output", type=Path, default=Path("artifacts/http-demo.json"))
    parser.add_argument("--evidence-dir", type=Path, help="PNG root (defaults to report directory)")
    parser.add_argument("--chromium-executable")
    parser.add_argument("--allow-unsandboxed-fixture", action="store_true")
    parser.add_argument("--max-actions", type=int, default=60)
    parser.add_argument("--max-states", type=int, default=10)
    parser.add_argument("--max-requests", type=int, default=100)
    parser.add_argument("--seconds", type=float, default=45)
    parser.add_argument("--cancel-file", type=Path)
    parser.add_argument("--deadline-monotonic", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()
    result = run_http_demo(defective=not args.clean, executable=args.chromium_executable,
                           allow_unsandboxed_fixture=args.allow_unsandboxed_fixture,
                           max_actions=args.max_actions, max_states=args.max_states,
                           max_requests=args.max_requests, seconds=args.seconds, cancel_file=args.cancel_file,
                           deadline_monotonic=args.deadline_monotonic,
                           evidence_dir=args.evidence_dir or args.output.parent, replay_path=args.replay_step,
                           activity_sink=stdout_event if args.activity else None, forms=args.forms, form_replay=args.form_replay)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "states": len(result["states"]),
                      "findings": len(result["findings"]), "report": str(args.output)}))
    return 0 if result["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
