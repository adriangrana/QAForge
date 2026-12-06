"""Manifest-bound browser worker. The trusted host owns all isolation/lifecycle.

Only the minimized observation payload leaves this process. No DB, resolver,
connector socket, target cookies, raw HTML or upstream headers are exported.
"""
from dataclasses import asdict
import json
import os
from pathlib import Path
import socket
import sys
import time

from .target_launch import MAX_PLAN_BYTES, decode_plan

PLAN_PATH = Path('/plan/launch.json')
REPORT_PATH = Path('/tmp/static-observations.json')
IPC_PATH = '/ipc/bridge.sock'


def load_manifest(path, expected_digest):
    with Path(path).open('rb') as stream:
        return decode_plan(stream.read(MAX_PLAN_BYTES + 1), expected_digest)


def stage_manifest(path, raw, expected_digest):
    plan = decode_plan(raw, expected_digest)
    # A fresh host-owned volume only. Never replace a reviewed plan.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(plan.encode())
    return plan


def require_isolated_browser():
    if ({name for _, name in socket.if_nameindex()} != {'lo'}
            or any(name.startswith('QAFORGE_DB_') for name in os.environ)
            or 'QAFORGE_API_TOKEN' in os.environ
            or any(Path(path).exists() for path in ('/connector', '/trust', '/cert'))):
        raise ValueError('Browser isolation prerequisites not met')
    with open('/proc/self/status', encoding='ascii') as stream:
        status = dict(line.rstrip().split(':\t', 1) for line in stream if ':\t' in line)
    if (os.geteuid() != 10001 or os.getegid() != 10001
            or any(int(status[k], 16) != 0 for k in ('CapEff', 'CapPrm', 'CapBnd', 'CapAmb'))
            or status['NoNewPrivs'] != '1'):
        raise ValueError('Browser privilege prerequisites not met')


def observe_browser(plan):
    require_isolated_browser()
    from playwright.sync_api import sync_playwright
    from .target_bridge import attach_static_routes, request_document
    from .target_static_explorer import explore_static
    deadline = time.monotonic() + plan.intent.seconds
    scope = plan.binding.policy.scope

    def fetch(url):
        return request_document(IPC_PATH, url, deadline=min(deadline, time.monotonic()+5))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            context = browser.new_context(java_script_enabled=False, service_workers='block')
            try:
                page = context.new_page()
                attach_static_routes(context, page, fetch, scope)
                seconds = int(deadline-time.monotonic())
                if seconds < 1:
                    raise TimeoutError('Browser startup exceeded budget')
                report = explore_static(page, scope, start_path=plan.start_path,
                                        max_pages=plan.max_pages, seconds=seconds)
                if context.cookies():
                    raise ValueError('Unexpected browser cookies')
            finally:
                context.close()
        finally:
            browser.close()
    if time.monotonic() >= deadline:
        raise TimeoutError('Browser observation exceeded budget')
    return report


def write_observations(path, report):
    from .target_report import MAX_REPORT_BYTES
    raw = json.dumps(asdict(report), ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError('Observation payload too large')
    with Path(path).open('xb') as stream:
        stream.write(raw)


def main():
    try:
        role, digest = sys.argv[1:]
        if role == 'stage':
            require_isolated_browser()
            raw = sys.stdin.buffer.read(MAX_PLAN_BYTES + 3)
            if raw.endswith(b'\r\n'):
                raw = raw[:-2]
            elif raw.endswith(b'\n'):
                raw = raw[:-1]
            stage_manifest(PLAN_PATH, raw, digest)
            print('Verified launch manifest staged')
        elif role == 'browser':
            plan = load_manifest(PLAN_PATH, digest)
            write_observations(REPORT_PATH, observe_browser(plan))
            print('Manifest-bound browser observations collected')
        else:
            raise ValueError('Unsupported runtime role')
    except Exception:
        print('Manifest runtime operation failed', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
