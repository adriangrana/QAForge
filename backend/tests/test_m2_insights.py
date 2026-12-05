"""Pure deterministic controls for cross-run fixture intelligence."""
import pytest
from qaforge.m2_insights import WINDOW_LIMIT, build_insights


def report(run, env="a", *, defective=True, form=False, project="p"):
    base = {"id": "bad" if defective else "ok", "url": "http://qaforge-demo.invalid/",
            "heading": "Home", "status": 500 if defective else 200,
            "signals": ["HTTP 500"] if defective else []}
    modal = {"id": "modal", "url": base["url"], "heading": "Dialog", "status": 200,
             "signals": [], "semantic": {"kind": "dialog", "id": "d", "open": True}}
    worker = {"states": [base, modal], "transitions": [
        {"from": base["id"], "to": modal["id"], "kind": "verified_semantic_click", "action": {"kind": "open_dialog"}}
    ], "findings": [{"classification": "confirmed", "oracle": "fixture-navigation-v1", "url": base["url"],
                     "http_status": 500, "actual": ["HTTP 500"], "state_id": base["id"]}] if defective else []}
    if form:
        worker["form_suite"] = {"contract": "http-demo-form-v1", "cases": [
            {"id": "at-min", "expected": 200, "observed": 500 if defective else 200,
             "classification": "confirmed" if defective else "passed"}]}
    return {"id": run, "project_id": project, "environment_id": env, "imported_at": run,
            "report": {"worker": worker}}


def test_deduplicates_findings_and_preserves_observations():
    rows = [report("3", "b", form=True), report("2", form=True, defective=False), report("1", form=True)]
    result = build_insights("p", None, rows)
    assert result["reports_included"] == 3 and not result["truncated"]
    assert len(result["findings"]) == 2
    for finding in result["findings"]:
        assert [o["run_id"] for o in finding["occurrences"]] == ["3", "1"]
        assert {o["environment_id"] for o in finding["occurrences"]} == {"a", "b"}
        assert "status" not in finding  # absence in run 2 is not a resolution
    assert build_insights("p", None, rows) == result


def test_logical_graph_retains_variants_and_same_url_semantics():
    result = build_insights("p", None, [report("2", defective=False), report("1")])
    assert len(result["states"]) == 2 and len(result["transitions"]) == 1
    base = next(s for s in result["states"] if s["semantic"] is None)
    assert {o["state_id"] for o in base["observations"]} == {"bad", "ok"}
    assert {o["http_status"] for o in base["observations"]} == {200, 500}
    assert len(result["transitions"][0]["observations"]) == 2


def test_scope_and_empty_controls():
    assert build_insights("p", "a", [])["findings"] == []
    with pytest.raises(ValueError):
        build_insights("p", "a", [report("1", "b")])
    with pytest.raises(ValueError):
        build_insights("p", None, [report("1", project="wrong")])
    a = build_insights("p", "a", [report("1")])["findings"][0]["id"]
    b = build_insights("other", "a", [report("1", project="other")])["findings"][0]["id"]
    assert a != b


def test_window_is_bounded_and_only_confirmed_findings_count():
    rows = [report(str(i)) for i in range(WINDOW_LIMIT + 1)]
    rows[0]["report"]["worker"]["findings"][0]["classification"] = "suspected"
    result = build_insights("p", "a", rows)
    assert result["truncated"] and result["reports_included"] == WINDOW_LIMIT
    assert len(result["findings"][0]["occurrences"]) == WINDOW_LIMIT - 1
    with pytest.raises(ValueError):
        build_insights("p", "a", rows + [report("extra")])


def test_distinct_failure_signatures_remain_distinct():
    first, second = report("2", form=True), report("1", form=True)
    second["report"]["worker"]["findings"][0]["actual"] = ["Script error"]
    second["report"]["worker"]["form_suite"]["cases"][0]["observed"] = 503
    result = build_insights("p", "a", [first, second])
    assert len(result["findings"]) == 4
    assert all(len(f["occurrences"]) == 1 for f in result["findings"])
