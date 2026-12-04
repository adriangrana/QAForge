"""Execute actual generated TypeScript tests against both synthetic fixture modes."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from qaforge.http_demo import run_http_demo
from qaforge.http_fixture import fixture
from qaforge.regression_export import export_regression

ROOT = Path("/opt/qaforge-export")


def test_exported_regressions():
    report = run_http_demo()
    assert report["status"] == "completed", report
    assert len(report["findings"]) == 2
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        root = Path(folder)
        for finding in report["findings"]:
            state_id = finding["state_id"]
            source = export_regression(report, state_id)
            assert source == export_regression(report, state_id)
            (root / (state_id + ".spec.ts")).write_text(source, encoding="utf-8")
        (root / "playwright.config.ts").write_text(
            "import { defineConfig } from '@playwright/test';\n"
            "export default defineConfig({testDir: '.', workers: 1, retries: 0,"
            " reporter: 'json', timeout: 20000});\n", encoding="utf-8")
        for defective in (False, True):
            with fixture(defective=defective) as (proxy, audit):
                env = {**os.environ, "QAFORGE_FIXTURE_PROXY": proxy}
                result = subprocess.run(
                    ["node", str(ROOT / "node_modules/@playwright/test/cli.js"),
                     "test", "--config", str(root / "playwright.config.ts")],
                    cwd=root, env=env, capture_output=True, text=True, timeout=70,
                )
                assert result.stdout.strip(), result.stderr
                data = json.loads(result.stdout)
                assert not data.get("errors"), data
                observed = {}
                for suite in data["suites"]:
                    for spec in suite["specs"]:
                        assert len(spec["tests"]) == 1
                        runs = spec["tests"][0]["results"]
                        assert len(runs) == 1
                        observed[spec["title"]] = runs[0]
                assert set(observed) == {
                    "QAForge regression: http-status", "QAForge regression: page-error"}
                for title, outcome in observed.items():
                    if not defective:
                        assert outcome["status"] == "passed", outcome
                    else:
                        assert outcome["status"] == "failed", outcome
                        message = outcome["error"]["message"]
                        if title.endswith("http-status"):
                            assert "QAForge healthy oracle: HTTP status" in message and "404" in message, message
                        else:
                            assert "QAForge healthy oracle: no uncaught page errors" in message, message
                            assert "Fixture status initialization failed" in message, message
                assert result.returncode == (1 if defective else 0), result.stderr
                assert audit["accepted"] >= 4
                assert audit["budget_denied"] == 0


def test_export_rejects_unconfirmed_and_unverified_paths():
    import copy

    report = run_http_demo()
    assert report["status"] == "completed", report
    state_id = report["findings"][0]["state_id"]
    altered = copy.deepcopy(report)
    altered["findings"][0]["classification"] = "suspected"
    with pytest.raises(ValueError):
        export_regression(altered, state_id)
    altered = copy.deepcopy(report)
    altered["findings"][0]["path"] = ["http://outside.invalid/"]
    with pytest.raises(ValueError):
        export_regression(altered, state_id)
    altered = copy.deepcopy(report)
    altered["transitions"] = []
    with pytest.raises(ValueError):
        export_regression(altered, state_id)
    with pytest.raises(ValueError):
        export_regression(report, "0" * 64)


def test_exported_form_regression():
    from qaforge.form_export import export_form_regression

    report = run_http_demo(forms=True)
    assert report["status"] == "completed", report
    source = export_form_regression(report, "at-min")
    assert source == export_form_regression(report, "at-min")
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        root = Path(folder)
        (root / "form.spec.ts").write_text(source, encoding="utf-8")
        (root / "playwright.config.ts").write_text(
            "import { defineConfig } from '@playwright/test';\n"
            "export default defineConfig({testDir: '.', workers: 1, retries: 0,"
            " reporter: 'json', timeout: 20000});\n", encoding="utf-8")
        for defective in (False, True):
            with fixture(defective=defective, forms=True) as (proxy, audit):
                env = {**os.environ, "QAFORGE_FIXTURE_PROXY": proxy}
                result = subprocess.run(
                    ["node", str(ROOT / "node_modules/@playwright/test/cli.js"),
                     "test", "--config", str(root / "playwright.config.ts")],
                    cwd=root, env=env, capture_output=True, text=True, timeout=70,
                )
                assert result.stdout.strip(), result.stderr
                data = json.loads(result.stdout)
                assert not data.get("errors"), data
                specs = [spec for suite in data["suites"] for spec in suite["specs"]]
                assert len(specs) == 1 and specs[0]["title"] == "QAForge regression: form-at-min"
                runs = specs[0]["tests"][0]["results"]
                assert len(runs) == 1
                outcome = runs[0]
                if defective:
                    assert outcome["status"] == "failed", outcome
                    message = outcome["error"]["message"]
                    assert "QAForge healthy oracle: form contract HTTP status" in message and "500" in message, message
                else:
                    assert outcome["status"] == "passed", outcome
                assert result.returncode == (1 if defective else 0), result.stderr
                assert audit["form_posts"] == 1
                assert audit["denied"] == audit["budget_denied"] == 0


def test_form_export_rejects_unconfirmed_or_invalid_cases():
    from copy import deepcopy
    from qaforge.form_export import export_form_regression

    report = run_http_demo(forms=True)
    assert report["status"] == "completed", report
    for case_id in ("required", "conflict", "unknown", "../at-min"):
        with pytest.raises(ValueError):
            export_form_regression(report, case_id)
    altered = deepcopy(report)
    altered["form_suite"]["cases"][3]["replays"] = [500, 200]
    with pytest.raises(ValueError):
        export_form_regression(altered, "at-min")
    altered = deepcopy(report)
    altered["transport_audit"]["form_posts"] = 0
    with pytest.raises(ValueError):
        export_form_regression(altered, "at-min")
    clean = run_http_demo(defective=False, forms=True)
    assert clean["status"] == "completed", clean
    with pytest.raises(ValueError):
        export_form_regression(clean, "at-min")


@pytest.mark.parametrize("scenario", ["unexpected-asset", "altered-link", "altered-form", "unexpected-post", "unknown-page-error"])
def test_export_policy_rejects_unapproved_behavior(monkeypatch, scenario):
    from http.server import BaseHTTPRequestHandler
    from qaforge import http_fixture
    from qaforge.form_export import export_form_regression
    from isolated_acceptance import local_trap

    forms = scenario in {"altered-form", "unexpected-post"}
    report = run_http_demo(forms=forms)
    assert report["status"] == "completed", report
    if forms:
        source = export_form_regression(report, "at-min")
    else:
        target = "/status" if scenario == "unknown-page-error" else "/broken"
        finding = next(f for f in report["findings"] if f["url"].endswith(target))
        source = export_regression(report, finding["state_id"])

    with local_trap() as (trap, hits):
        original_header = BaseHTTPRequestHandler.send_header

        def relaxed_header(self, keyword, value):
            if keyword.lower() != "content-security-policy":
                return original_header(self, keyword, value)

        # Test-only: exercise the browser gate rather than let fixture CSP
        # prevent the attempted asset/POST before routing sees it.
        monkeypatch.setattr(BaseHTTPRequestHandler, "send_header", relaxed_header)
        expected = "QAForge policy: unexpected browser surface or request"
        if scenario == "unexpected-asset":
            monkeypatch.setitem(http_fixture.PAGES, "/", http_fixture.PAGES["/"] + f'<img src="{trap}">')
        elif scenario == "altered-link":
            monkeypatch.setitem(http_fixture.PAGES, "/", http_fixture.PAGES["/"].replace(
                'href="/broken"', 'href="/broken" target="_blank"'))
            expected = "QAForge policy: unapproved navigation control"
        elif scenario == "altered-form":
            monkeypatch.setattr(http_fixture, "FORM_HTML", http_fixture.FORM_HTML.replace(
                'id="fixture-form"', 'id="fixture-form" target="_blank"'))
            expected = "QAForge policy: unapproved form schema"
        elif scenario == "unexpected-post":
            monkeypatch.setitem(http_fixture.PAGES, "/catalog", http_fixture.PAGES["/catalog"] +
                '<script>try {const r=new XMLHttpRequest();r.open("POST","/form-submit",false);'
                'r.setRequestHeader("Content-Type","application/x-www-form-urlencoded");'
                'r.send("name=aa&email=qa%40example.invalid");}catch(e){}</script>')
        else:
            monkeypatch.setitem(http_fixture.PAGES, "/status", http_fixture.PAGES["/status"] +
                '<script>throw new Error("QAFORGE_EXPORT_CANARY_2026")</script>')
            expected = "Unapproved fixture page error"

        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            (root / "regression.spec.ts").write_text(source, encoding="utf-8")
            (root / "playwright.config.ts").write_text(
                "import { defineConfig } from '@playwright/test';\n"
                "export default defineConfig({testDir: '.', workers: 1, retries: 0,"
                " reporter: 'json', timeout: 20000});\n", encoding="utf-8")
            with fixture(defective=False, forms=forms) as (proxy, audit):
                result = subprocess.run(
                    ["node", str(ROOT / "node_modules/@playwright/test/cli.js"),
                     "test", "--config", str(root / "playwright.config.ts")],
                    cwd=root, env={**os.environ, "QAFORGE_FIXTURE_PROXY": proxy},
                    capture_output=True, text=True, timeout=70,
                )
                assert result.returncode == 1, result.stderr
                data = json.loads(result.stdout)
                assert not data.get("errors"), data
                specs = [spec for suite in data["suites"] for spec in suite["specs"]]
                assert len(specs) == 1 and len(specs[0]["tests"]) == 1
                outcomes = specs[0]["tests"][0]["results"]
                assert len(outcomes) == 1
                outcome = outcomes[0]
                assert outcome["status"] == "failed", outcome
                assert expected in outcome["error"]["message"], outcome
                assert "QAFORGE_EXPORT_CANARY_2026" not in result.stdout + result.stderr
                assert audit.get("form_posts", 0) == 0
                assert audit["accepted"] == (2 if scenario == "unknown-page-error" else 1)
                assert hits == []
