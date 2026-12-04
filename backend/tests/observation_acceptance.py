"""Real isolated browser controls for report minimization and unsafe screenshot omission."""
from copy import deepcopy
import json

import pytest

from qaforge import http_fixture, http_demo, form_runner
from qaforge.observation_policy import approved_evidence_document, validate_completed_envelope
from qaforge.regression_export import export_regression
from qaforge.form_export import export_form_regression

CANARY = "QAFORGE_SYNTHETIC_SECRET_7f91c2"


def test_canary_visible_in_browser_but_absent_from_outputs(monkeypatch, tmp_path, capsys):
    original = http_fixture.PAGES["/broken"]
    monkeypatch.setitem(http_fixture.PAGES, "/broken", original +
                        f'<p id="canary">{CANARY}</p><a href="/catalog?token={CANARY}">Secret link</a>')
    form_html = http_fixture.form_response_html
    monkeypatch.setattr(http_fixture, "form_response_html",
                        lambda status: form_html(status) + f'<p id="canary">{CANARY}</p>')
    seen = []

    def inspect(page, status):
        if page.url.endswith(("/broken", "/form-submit")):
            assert page.locator("#canary").inner_text() == CANARY
            seen.append(page.url)
            assert not approved_evidence_document(page, status)
            return False
        return approved_evidence_document(page, status)

    monkeypatch.setattr(http_demo, "approved_evidence_document", inspect)
    monkeypatch.setattr(form_runner, "approved_evidence_document", inspect)
    events = []
    worker = http_demo.run_http_demo(forms=True, activity_sink=events.append, evidence_dir=tmp_path)
    assert worker["status"] == "completed", worker
    envelope = {"supervisor":{"status":"completed","returncode":0,"elapsed_seconds":0}, "worker":worker}
    validate_completed_envelope(envelope)
    assert len(seen) == 2
    assert {url.rsplit("/", 1)[-1] for url in seen} == {"broken", "form-submit"}
    assert CANARY not in json.dumps(envelope)
    assert CANARY not in json.dumps(events)
    assert any(d["reason"] == "unapproved link omitted" for d in worker["denials"])
    broken = next(f for f in worker["findings"] if f["url"].endswith("/broken"))
    status = next(f for f in worker["findings"] if f["url"].endswith("/status"))
    form = next(c for c in worker["form_suite"]["cases"] if c["id"] == "at-min")
    for f in (broken, form):
        assert f["classification"] == "confirmed"
        assert f["evidence"] == []
        assert f["evidence_omission"] == "unapproved evidence document omitted"
    assert len(status["evidence"]) == 1
    assert len(list(tmp_path.rglob("*.png"))) == 1
    for f in worker["findings"]:
        assert CANARY not in export_regression(worker, f["state_id"])
    assert CANARY not in export_form_regression(worker, "at-min")
    captured = capsys.readouterr()
    assert CANARY not in captured.out + captured.err
    for field in ("heading", "signals", "unknown"):
        altered = deepcopy(envelope)
        state = altered["worker"]["states"][0]
        state[field] = [CANARY] if field == "signals" else CANARY
        with pytest.raises(ValueError):
            validate_completed_envelope(altered)
    altered = deepcopy(envelope)
    del altered["worker"]["observation_policy"]
    validate_completed_envelope(altered, require_version=False)
    altered["worker"]["states"][0]["heading"] = CANARY
    with pytest.raises(ValueError):
        validate_completed_envelope(altered, require_version=False)


@pytest.mark.parametrize("channel", ["heading", "javascript", "exception"])
def test_unknown_observation_fails_without_exposing_raw_content(monkeypatch, tmp_path, capsys, channel):
    if channel == "heading":
        monkeypatch.setitem(http_fixture.PAGES, "/", http_fixture.PAGES["/"].replace("Home</h1>", CANARY + "</h1>"))
    elif channel == "javascript":
        monkeypatch.setitem(http_fixture.PAGES, "/", http_fixture.PAGES["/"] + f'<script>throw new Error("{CANARY}")</script>')
    else:
        def fail(*args):
            raise RuntimeError(CANARY)
        monkeypatch.setattr(http_demo, "fingerprint", fail)
    events = []
    worker = http_demo.run_http_demo(defective=False, activity_sink=events.append, evidence_dir=tmp_path)
    assert worker["status"] == "failed"
    assert worker["error"] in ("Unapproved fixture observation omitted", "Fixture observation failed")
    assert CANARY not in json.dumps(worker)
    assert CANARY not in json.dumps(events)
    assert not list(tmp_path.rglob("*.png"))
    captured = capsys.readouterr()
    assert CANARY not in captured.out + captured.err
