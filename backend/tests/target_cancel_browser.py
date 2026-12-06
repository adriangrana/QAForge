"""Controlled-only pause after the first real approved document read.

Never a production browser role. The host must remove the live container.
"""
import sys
import time

from qaforge import target_bridge
from qaforge.target_runtime import PLAN_PATH, load_manifest, observe_browser


def main():
    plan = load_manifest(PLAN_PATH, sys.argv[1])
    assert plan.binding.policy.scope.origin == "https://example.com"
    assert plan.start_path == "/" and plan.intent.max_requests == plan.max_pages == 2
    original = target_bridge.request_document

    def pause_after_read(path, url, *, deadline):
        doc = original(path, url, deadline=deadline)
        assert url == "https://example.com/" and doc.status == 200
        print("Live Chromium reached cancellation barrier after approved read", flush=True)
        time.sleep(60)
        raise AssertionError("Trusted host did not remove cancelled browser")

    target_bridge.request_document = pause_after_read
    observe_browser(plan)
    raise AssertionError("Cancellation fixture unexpectedly completed")


if __name__ == "__main__":
    main()
