"""Explicit real-browser gate: python -m pytest -q backend/tests/http_browser_acceptance.py"""
import os

import pytest

from qaforge.http_demo import run_http_demo


@pytest.mark.parametrize("defective", [True, False])
def test_real_http_navigation(defective):
    report = run_http_demo(defective=defective, executable=os.environ.get("QAFORGE_CHROMIUM"),
                           allow_unsandboxed_fixture=os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1")
    assert report["status"] == "completed", report
    assert len(report["states"]) == 4
    assert len(report["transitions"]) == 7
    assert all(t["kind"] == "verified_click" for t in report["transitions"])
    assert report["transport_audit"]["accepted"] > 0
    assert any(d["source"] == "action" for d in report["denials"])
    if defective:
        assert len(report["findings"]) == 2
        assert all(f["classification"] == "confirmed" for f in report["findings"])
        assert {tuple(f["actual"]) for f in report["findings"]} == {
            ("HTTP 404",), ("Fixture status initialization failed",)}
    else:
        assert report["findings"] == []
