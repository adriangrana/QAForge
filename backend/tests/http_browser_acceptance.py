"""Explicit real-browser gate: python -m pytest -q backend/tests/http_browser_acceptance.py"""
import hashlib
import json
import os

import pytest

from qaforge.http_demo import run_http_demo
from qaforge.supervisor import run_supervised
from qaforge.semantic import DIALOG_URL, SEMANTIC_VERSION, validate_graph, state_id, ACTION
from qaforge.frontier import validate_worker_frontier, validate_frontier


@pytest.mark.parametrize("defective", [True, False])
def test_real_http_navigation(defective, tmp_path):
    report = run_http_demo(defective=defective, evidence_dir=tmp_path, executable=os.environ.get("QAFORGE_CHROMIUM"),
                           allow_unsandboxed_fixture=os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1")
    assert report["status"] == "completed", report
    assert len(report["states"]) == 5
    assert len(report["transitions"]) == 8
    assert report["semantic_version"] == SEMANTIC_VERSION
    assert validate_worker_frontier(report, completed=True)["pending"] == []
    base_states, nav_edges = validate_graph(report)
    assert len(base_states) == 4 and len(nav_edges) == 7
    base = next(s for s in base_states if s["url"] == DIALOG_URL)
    modal = next(s for s in report["states"] if "semantic" in s)
    assert modal["url"] == base["url"] and modal["id"] == state_id(base["id"])
    assert modal["id"] != base["id"] and modal["links"] == []
    edge = next(e for e in report["transitions"] if e["kind"] == "verified_semantic_click")
    assert edge["from"] == base["id"] and edge["to"] == modal["id"] and edge["action"] == ACTION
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


def test_semantic_action_budget_and_legacy_graph(tmp_path):
    from copy import deepcopy
    kwargs = {"executable": os.environ.get("QAFORGE_CHROMIUM"),
              "allow_unsandboxed_fixture": os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1"}
    events = []
    result = run_http_demo(defective=False, activity_sink=events.append, **kwargs)
    assert result["status"] == "completed", result
    assert len([e for e in events if e["kind"] == "semantic_action_started"]) == 1
    assert len([e for e in events if e["kind"] == "semantic_action_verified"]) == 1
    opened = next(e for e in events if e["kind"] == "semantic_action_verified")
    started = next(e for e in events if e["kind"] == "semantic_action_started")
    assert opened["actions"] == started["actions"] and opened["http_status"] is None
    assert result["actions"] == len([e for e in events if e["kind"] == "navigation_started"]) + 1
    legacy = deepcopy(result)
    legacy["states"], legacy["transitions"] = validate_graph(legacy)
    del legacy["semantic_version"], legacy["frontier"]
    assert len(validate_graph(legacy)[0]) == 4
    for tamper in ("id", "url", "semantic", "action"):
        altered = deepcopy(result)
        modal = next(s for s in altered["states"] if "semantic" in s)
        if tamper == "action":
            edge = next(e for e in altered["transitions"] if e["kind"] == "verified_semantic_click")
            edge["action"]["control_id"] = "unapproved"
        elif tamper == "semantic":
            modal["semantic"]["open"] = False
        else:
            modal[tamper] = "invalid"
        with pytest.raises(ValueError):
            validate_graph(altered)
    exhausted = run_http_demo(defective=False, max_states=4, **kwargs)
    assert exhausted["status"] == "budget_exhausted", exhausted
    assert len(exhausted["states"]) == 4
    assert sum("semantic" in s for s in exhausted["states"]) == 1
    assert validate_worker_frontier(exhausted, max_states=4)["pending"]
    assert exhausted["frontier"]["dialog_pending"] is False

    limited_events = []
    limited = run_http_demo(defective=False, max_states=3, activity_sink=limited_events.append, **kwargs)
    assert limited["status"] == "budget_exhausted", limited
    assert len(limited["states"]) == 3
    assert not any("semantic" in s for s in limited["states"])
    assert not any(e["kind"] == "semantic_action_started" for e in limited_events)
    frontier = validate_worker_frontier(limited, max_states=3)
    assert frontier["dialog_pending"] and not frontier["navigation_complete"]
    assert frontier["pending"]
    for key, bad in (("states_observed", 4), ("pending", [{"kind":"navigation","path":["https://outside.invalid/"]}]), ("navigation_complete", True), ("dialog_pending", "yes")):
        tampered = deepcopy(frontier)
        tampered[key] = bad
        with pytest.raises(ValueError):
            validate_frontier(tampered, max_states=3)
    with pytest.raises(ValueError):
        validate_worker_frontier(limited, completed=True)


@pytest.mark.parametrize("alteration", ["submit", "duplicate", "inline-handler"])
def test_unapproved_semantic_control_is_not_clicked(monkeypatch, alteration):
    from qaforge import http_fixture

    original = http_fixture.DIALOG_HTML
    invalid = (original.replace('type="button"', 'type="submit"')
               if alteration == "submit" else original + '<button id="fixture-open-details">Duplicate</button>')
    if alteration == "inline-handler":
        invalid = original.replace('type="button"', 'type="button" onclick="void(0)"')
    monkeypatch.setattr(http_fixture, "DIALOG_HTML", invalid)
    events = []
    result = run_http_demo(defective=False, activity_sink=events.append,
                           executable=os.environ.get("QAFORGE_CHROMIUM"),
                           allow_unsandboxed_fixture=os.environ.get("QAFORGE_UNSANDBOXED_FIXTURE") == "1")
    assert result["status"] == "failed", result
    assert not any(e["kind"] == "semantic_action_started" for e in events)
    assert not any("semantic" in s for s in result["states"])
    assert not any(t["kind"] == "verified_semantic_click" for t in result["transitions"])



def test_rate_exhaustion_is_not_a_confirmed_application_defect(monkeypatch, tmp_path):
    from qaforge import http_fixture

    monkeypatch.setattr(http_fixture, "RATE_PER_SECOND", 0)
    monkeypatch.setattr(http_fixture, "RATE_BURST", 1)
    events = []
    report = run_http_demo(defective=False, evidence_dir=tmp_path, activity_sink=events.append)
    assert report["status"] == "budget_exhausted", report
    assert report["transport_audit"]["rate_denied"] >= 1
    assert report["transport_audit"]["accepted"] == 1
    assert report["findings"] == []
    assert not list(tmp_path.rglob("*.png"))
    assert not report["frontier"]["navigation_complete"]
    assert events[-1]["status"] == "budget_exhausted"
    assert not any(e["kind"] == "finding_confirmed" or e.get("status") == "completed" for e in events)
    assert not any(e.get("http_status") == 429 for e in events)


@pytest.mark.parametrize("attribute", ['target="_blank"', 'onclick="void(0)"', 'download'])
def test_unapproved_link_attributes_are_not_clicked(monkeypatch, attribute):
    from qaforge import http_fixture

    original = http_fixture.PAGES["/"]
    monkeypatch.setitem(http_fixture.PAGES, "/", original.replace(
        'href="/broken"', 'href="/broken" ' + attribute))
    events = []
    result = run_http_demo(defective=False, activity_sink=events.append)
    assert result["status"] == "failed", result
    assert {"source": "action", "reason": "unapproved link omitted"} in result["denials"]
    assert not any(e["kind"] == "navigation_started" and e["url"].endswith("/broken") for e in events)
    assert not result["findings"]


def test_unapproved_form_attributes_are_rejected_before_fill_or_submit(monkeypatch):
    from qaforge import http_fixture

    monkeypatch.setattr(http_fixture, "FORM_HTML",
                        http_fixture.FORM_HTML.replace('id="fixture-form"', 'id="fixture-form" target="_blank"'))
    events = []
    result = run_http_demo(defective=False, forms=True, activity_sink=events.append)
    assert result["status"] == "failed", result
    assert result["transport_audit"]["form_posts"] == 0
    assert not any(e["kind"] in {"form_case_started", "form_submitted"} for e in events)
