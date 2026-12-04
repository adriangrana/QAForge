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
