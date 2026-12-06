from copy import deepcopy
import pytest
from qaforge.regression_model import baseline_eligible, compare_runs, validate_build_ref


def run(run_id, outcome="not_observed", build="build-1"):
    return {"id": run_id, "project_id": "p", "environment_id": "e", "suite_id": "s",
            "build_ref": build, "mode": "clean", "status": "terminal", "outcome": outcome,
            "items": [{"ordinal": 1, "test_id": "t", "source_run_id": "r", "source_state_id": "state",
                       "plan_sha256": "a"*64, "source_report_sha256": "b"*64,
                       "max_actions": 60, "max_states": 10, "max_requests": 100, "seconds": 45,
                       "job_id": run_id+"-job", "status": "completed", "replay_result": {"outcome": outcome}}]}


@pytest.mark.parametrize("label", [None, "v1.2.3", "build-1", "abc_DEF"])
def test_label(label):
    assert validate_build_ref(label) == label


@pytest.mark.parametrize("label", ["", " a", "a\n", "https://x", "a"*81, 5])
def test_bad_label(label):
    with pytest.raises(ValueError):
        validate_build_ref(label)


@pytest.mark.parametrize("old,new,change", [
    ("not_observed","reproduced","newly_reproduced"),
    ("reproduced","not_observed","no_longer_observed"),
    ("not_observed","not_observed","unchanged"),
    ("reproduced","reproduced","unchanged")])
def test_observation_changes(old,new,change):
    result = compare_runs(run("a",old),run("b",new,"build-2"))
    assert result["counts"][change] == 1 and result["complete"]
    assert result["build_identity"] == "operator_label" and result["classification"] == "comparison_only"


@pytest.mark.parametrize("status,outcome", [("failed",None),("cancelled",None),("completed","diverged")])
def test_incomplete_is_not_a_fix(status,outcome):
    candidate=run("b","incomplete")
    candidate["items"][0].update(status=status,replay_result={"outcome":outcome})
    result=compare_runs(run("a","reproduced"),candidate)
    assert result["counts"]["incomparable"] == 1 and not result["complete"]
    assert result["counts"]["no_longer_observed"] == 0
    assert not baseline_eligible(candidate)


@pytest.mark.parametrize("key,value", [("project_id","other"),("environment_id","other"),("suite_id","other"),
    ("id","a"),("build_ref",None),("status","queued")])
def test_incompatible_run(key,value):
    candidate=run("b")
    candidate[key]=value
    with pytest.raises(ValueError):
        compare_runs(run("a"),candidate)


@pytest.mark.parametrize("key,value", [("test_id","other"),("plan_sha256","c"*64),("source_report_sha256","c"*64),
    ("source_run_id","other"),("seconds",20),("max_requests",10)])
def test_incompatible_member(key,value):
    candidate=run("b")
    candidate["items"][0][key]=value
    with pytest.raises(ValueError):
        compare_runs(run("a"),candidate)


def test_empty_or_legacy_baseline():
    assert not baseline_eligible(run("a",build=None))
    a=deepcopy(run("a"))
    a["items"]=[]
    assert not baseline_eligible(a)
    with pytest.raises(ValueError):
        compare_runs(a,run("b"))
