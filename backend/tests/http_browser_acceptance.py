"""Explicit real-browser gate: python -m pytest -q backend/tests/http_browser_acceptance.py"""
import hashlib
import json
import os

import pytest

from qaforge.http_demo import run_http_demo
from qaforge.supervisor import run_supervised


@pytest.mark.parametrize("defective", [True, False])
def test_real_http_navigation(defective, tmp_path):
    report = run_http_demo(defective=defective, evidence_dir=tmp_path, executable=os.environ.get("QAFORGE_CHROMIUM"),
                           allow_unsandboxed_fixture=os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1")
    assert report["status"] == "completed", report
    assert len(report["states"]) == 4
    assert len(report["transitions"]) == 7
    assert all(t["kind"] == "verified_click" for t in report["transitions"])
    assert report["transport_audit"]["accepted"] > 0
    assert any(d["source"] == "action" for d in report["denials"])
    by_id = {state["id"]: state for state in report["states"]}
    for transition in report["transitions"]:
        assert transition["path"][-1] == by_id[transition["to"]]["url"]
    if defective:
        assert len(report["findings"]) == 2
        assert all(f["classification"] == "confirmed" for f in report["findings"])
        assert {tuple(f["actual"]) for f in report["findings"]} == {
            ("HTTP 404",), ("Fixture status initialization failed",)}
        for finding in report["findings"]:
            state = by_id[finding["state_id"]]
            assert finding["path"] == state["path"]
            assert finding["http_status"] == state["status"]
            assert finding["replays"] == [finding["actual"]] * 2
            assert len(finding["replay_details"]) == 2
            for replay in finding["replay_details"]:
                assert replay == {"state_id": state["id"], "url": state["url"],
                                  "path": state["path"], "http_status": state["status"],
                                  "signals": finding["actual"], "matches": True}
            assert finding["evidence_omission"] is None
            assert len(finding["evidence"]) == 1
            evidence = finding["evidence"][0]
            assert evidence["kind"] == "fixture_screenshot"
            assert evidence["replay"] == 2
            artifact = tmp_path / evidence["file"]
            assert artifact.resolve().is_relative_to(tmp_path.resolve())
            image = artifact.read_bytes()
            assert image.startswith(b"\x89PNG\r\n\x1a\n")
            assert len(image) == evidence["bytes"]
            assert hashlib.sha256(image).hexdigest() == evidence["sha256"]
        assert len(list(tmp_path.rglob("*.png"))) == 2
    else:
        assert report["findings"] == []
        assert not list(tmp_path.iterdir())


def test_incomplete_reproduction_has_no_evidence(tmp_path):
    report = run_http_demo(max_actions=3, evidence_dir=tmp_path,
                           executable=os.environ.get("QAFORGE_CHROMIUM"),
                           allow_unsandboxed_fixture=os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1")
    assert report["status"] == "budget_exhausted", report
    assert len(report["findings"]) == 1
    finding = report["findings"][0]
    assert finding["classification"] == "suspected"
    assert finding["evidence"] == []
    assert finding["evidence_omission"] == "reproduction incomplete"
    assert not list(tmp_path.iterdir())



@pytest.mark.skipif(os.name != "posix", reason="POSIX supervisor required")
def test_supervised_evidence_survives_worker_exit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    output = tmp_path / "report.json"
    result = run_supervised(output=output)
    assert result["supervisor"]["status"] == "completed", result
    assert json.loads(output.read_text()) == result
    findings = result["worker"]["findings"]
    assert len(findings) == 2
    for finding in findings:
        assert finding["classification"] == "confirmed"
        assert finding["evidence_omission"] is None
        assert len(finding["evidence"]) == 1
        evidence = finding["evidence"][0]
        artifact = output.parent / evidence["file"]
        assert artifact.is_file()
        assert hashlib.sha256(artifact.read_bytes()).hexdigest() == evidence["sha256"]
