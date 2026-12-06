"""Compare exact fixture suite evidence, not inferred production health."""
import re

BUILD_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
OUTCOMES = {"not_observed", "reproduced"}


def validate_build_ref(value):
    if value is not None and (type(value) is not str or not BUILD_REF.fullmatch(value)):
        raise ValueError("Invalid operator build label")
    return value


def observed(item):
    result = item.get("replay_result")
    if item["status"] == "completed" and isinstance(result, dict):
        outcome = result.get("outcome")
        if outcome in OUTCOMES:
            return outcome
    return None


def baseline_eligible(run):
    return (run["status"] == "terminal" and run["outcome"] in OUTCOMES
            and validate_build_ref(run["build_ref"]) is not None
            and bool(run["items"]) and all(observed(item) for item in run["items"]))


def compare_runs(baseline, candidate):
    if (not baseline_eligible(baseline) or candidate["status"] != "terminal"
            or validate_build_ref(candidate["build_ref"]) is None
            or baseline["id"] == candidate["id"]
            or any(baseline[k] != candidate[k] for k in ("project_id", "environment_id", "suite_id"))):
        raise ValueError("Suite runs are not comparable")
    keys = ("ordinal", "test_id", "source_run_id", "source_state_id", "plan_sha256",
            "source_report_sha256", "max_actions", "max_states", "max_requests", "seconds")
    left, right = baseline["items"], candidate["items"]
    if not 1 <= len(left) == len(right) <= 10 or any(
            tuple(a[k] for k in keys) != tuple(b[k] for k in keys) for a,b in zip(left,right)):
        raise ValueError("Suite membership or execution budgets differ")
    counts = dict.fromkeys(("newly_reproduced", "no_longer_observed", "unchanged", "incomparable"), 0)
    rows = []
    for a,b in zip(left,right):
        old,new = observed(a),observed(b)
        if new is None:
            change = "incomparable"
        elif old == new:
            change = "unchanged"
        elif new == "reproduced":
            change = "newly_reproduced"
        else:
            change = "no_longer_observed"
        counts[change] += 1
        rows.append({"test_id": a["test_id"], "ordinal": a["ordinal"],
                     "baseline_job_id": a["job_id"], "candidate_job_id": b["job_id"],
                     "baseline_outcome": old, "candidate_outcome": new,
                     "candidate_status": b["status"], "change": change})
    def identity(run):
        return {k: run[k] for k in ("id", "build_ref", "mode", "status", "outcome")}
    return {"schema": "fixture-regression-v1", "classification": "comparison_only",
            "build_identity": "operator_label", "project_id": baseline["project_id"],
            "environment_id": baseline["environment_id"], "suite_id": baseline["suite_id"],
            "baseline": identity(baseline), "candidate": identity(candidate),
            "counts": counts, "items": rows, "complete": counts["incomparable"] == 0}
