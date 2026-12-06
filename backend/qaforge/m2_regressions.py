"""Scoped immutable baselines and comparisons of actual persisted replay groups."""
from . import m1_store as store, m1_jobs as jobs, m2_test_library as library, m2_test_suites as suites
from .regression_model import baseline_eligible, compare_runs


def _run(conn, project, env, suite_id, run_id):
    run = conn.execute(
        "SELECT * FROM fixture_suite_runs WHERE project_id=%s AND environment_id=%s AND suite_id=%s AND id=%s",
        (project, env, suite_id, run_id)).fetchone()
    if run is None:
        raise library.Missing("Suite run not found")
    return suites._run_view(conn, run)


def _baseline(conn, project, env, suite_id):
    return conn.execute(
        "SELECT * FROM fixture_regression_baselines WHERE project_id=%s AND environment_id=%s AND suite_id=%s",
        (project, env, suite_id)).fetchone()


def _verify(conn, project, env, run):
    for item in run["items"]:
        saved, _ = library.read_saved(conn, project, env, item["test_id"])
        if any(saved[k] != item[k] for k in ("plan_sha256", "source_report_sha256")):
            raise ValueError("Replay evidence provenance mismatch")


def save_baseline(project, env, suite_id, run_id):
    with store.connect() as conn:
        jobs._lock(conn)
        jobs._expire(conn)
        run = _run(conn, project, env, suite_id, run_id)
        _verify(conn, project, env, run)
        if not baseline_eligible(run):
            raise library.Conflict("Baseline must be a labelled, fully observed terminal suite run")
        existing = _baseline(conn, project, env, suite_id)
        if existing:
            if existing["run_id"] != run_id:
                raise library.Conflict("Suite baseline is immutable")
            return existing
        return conn.execute(
            """INSERT INTO fixture_regression_baselines(suite_id,project_id,environment_id,run_id)
               VALUES (%s,%s,%s,%s) RETURNING *""", (suite_id, project, env, run_id)).fetchone()


def workspace(project, env, suite_id):
    with store.connect() as conn:
        jobs._lock(conn)
        jobs._expire(conn)
        suite = suites._suite(conn, project, env, suite_id)
        baseline = _baseline(conn, project, env, suite_id)
        rows = conn.execute(
            """SELECT * FROM fixture_suite_runs WHERE project_id=%s AND environment_id=%s AND suite_id=%s
               ORDER BY created_at DESC,id DESC LIMIT 21""", (project, env, suite_id)).fetchall()
        runs = [suites._run_view(conn, row) for row in rows[:20]]
        baseline_run = _run(conn, project, env, suite_id, baseline["run_id"]) if baseline else None
        return {"project_id": project, "environment_id": env, "suite_id": suite_id,
                "suite_name": suite["name"], "baseline": baseline_run, "runs": runs,
                "eligible_baseline_ids": [run["id"] for run in runs if baseline_eligible(run)],
                "window_truncated": len(rows) > 20}


def compare(project, env, suite_id, candidate_id):
    with store.connect() as conn:
        jobs._lock(conn)
        jobs._expire(conn)
        baseline = _baseline(conn, project, env, suite_id)
        if baseline is None:
            raise library.Missing("Baseline not found")
        before = _run(conn, project, env, suite_id, baseline["run_id"])
        after = _run(conn, project, env, suite_id, candidate_id)
        _verify(conn, project, env, before)
        _verify(conn, project, env, after)
        try:
            return compare_runs(before, after)
        except ValueError:
            raise library.Conflict("Suite runs are not comparable") from None
