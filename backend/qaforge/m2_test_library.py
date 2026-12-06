"""Persistent scoped fixture test library. Existing dispatcher owns every replay."""
from uuid import uuid4

from . import m1_store as store, m1_jobs as jobs
from .form_export import form_replay_plan, export_form_regression
from .regression_export import replay_plan, export_regression
from .test_library_model import MAX_SAVED, WINDOW, describe, source_refs, verified_worker, verify_saved


class Missing(ValueError):
    pass


class Conflict(ValueError):
    pass


SOURCE = "id,project_id,environment_id,report_sha256,report,imported_at"


def _source(conn, project_id, environment_id, run_id):
    row = conn.execute(f"SELECT {SOURCE} FROM fixture_runs WHERE project_id=%s AND environment_id=%s AND id=%s",
                       (project_id, environment_id, run_id)).fetchone()
    if row is None:
        raise Missing("Source report not found")
    return row


def _describe(worker, ref):
    return describe(worker, ref, navigation_plan=replay_plan, form_plan=form_replay_plan)


def _item(source, ref):
    return _describe(verified_worker(source), ref)


def _view(saved, source, item):
    verify_saved(saved, source, item)
    return {**saved, **item}


def list_library(project_id, environment_id):
    with store.connect() as conn:
        saved = conn.execute(
            """SELECT * FROM fixture_saved_tests WHERE project_id=%s AND environment_id=%s
               ORDER BY created_at DESC,id DESC LIMIT %s""", (project_id, environment_id, MAX_SAVED)).fetchall()
        sources = conn.execute(
            f"""SELECT {SOURCE} FROM fixture_runs WHERE project_id=%s AND environment_id=%s
                ORDER BY imported_at DESC,id DESC LIMIT %s""", (project_id, environment_id, WINDOW+1)).fetchall()
        source_cache = {source["id"]: source for source in sources}
        views = []
        for record in saved:
            source = source_cache.get(record["source_run_id"])
            if source is None:
                source = _source(conn, project_id, environment_id, record["source_run_id"])
                source_cache[source["id"]] = source
            views.append(_view(record, source, _item(source, record["source_ref"])))
        existing = {(item["source_run_id"], item["source_ref"]) for item in saved}
        candidates = []
        for source in sources[:WINDOW]:
            worker = verified_worker(source)
            for ref in source_refs(worker):
                if (source["id"], ref) in existing:
                    continue
                try:
                    item = _describe(worker, ref)
                except ValueError:
                    # Historical confirmed findings may not meet the current replay contract.
                    continue
                candidates.append({**item, "source_run_id": source["id"],
                                   "source_report_sha256": source["report_sha256"], "imported_at": source["imported_at"]})
        return {"items": views, "candidates": candidates, "candidate_window": WINDOW,
                "candidate_window_truncated": len(sources) > WINDOW, "max_saved": MAX_SAVED,
                "project_id": project_id, "environment_id": environment_id}


def save(project_id, environment_id, source_run_id, source_ref):
    with store.connect() as conn:
        # Serialize the per-environment capacity check and duplicate save.
        env = conn.execute("SELECT id FROM fixture_environments WHERE project_id=%s AND id=%s FOR UPDATE",
                           (project_id, environment_id)).fetchone()
        if env is None:
            raise Missing("Environment not found")
        source = _source(conn, project_id, environment_id, source_run_id)
        item = _item(source, source_ref)
        existing = conn.execute("SELECT * FROM fixture_saved_tests WHERE source_run_id=%s AND source_ref=%s",
                                (source_run_id, source_ref)).fetchone()
        if existing is not None:
            return _view(existing, source, item)
        count = conn.execute("SELECT count(*) AS n FROM fixture_saved_tests WHERE project_id=%s AND environment_id=%s",
                             (project_id, environment_id)).fetchone()["n"]
        if count >= MAX_SAVED:
            raise Conflict("Saved test limit reached")
        saved = conn.execute(
            """INSERT INTO fixture_saved_tests
               (id,project_id,environment_id,source_run_id,source_ref,source_report_sha256,plan_sha256)
               VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (uuid4(), project_id, environment_id, source_run_id, source_ref, source["report_sha256"], item["plan_sha256"])).fetchone()
        return _view(saved, source, item)


def _read(project_id, environment_id, test_id):
    with store.connect() as conn:
        return read_saved(conn, project_id, environment_id, test_id)


def read_saved(conn, project_id, environment_id, test_id):
    """Verify immutable saved provenance inside the caller's transaction."""
    saved = conn.execute("SELECT * FROM fixture_saved_tests WHERE project_id=%s AND environment_id=%s AND id=%s",
                         (project_id, environment_id, test_id)).fetchone()
    if saved is None:
        raise Missing("Saved test not found")
    source = _source(conn, project_id, environment_id, saved["source_run_id"])
    worker = verified_worker(source)
    item = _describe(worker, saved["source_ref"])
    verify_saved(saved, source, item)
    return saved, worker


def export(project_id, environment_id, test_id):
    saved, worker = _read(project_id, environment_id, test_id)
    ref = saved["source_ref"]
    return export_form_regression(worker, ref[5:]) if ref.startswith("form:") else export_regression(worker, ref)


def replay(project_id, environment_id, test_id, key, mode):
    saved, _ = _read(project_id, environment_id, test_id)
    return jobs.enqueue(key, mode, source_run_id=saved["source_run_id"], source_state_id=saved["source_ref"],
                        project_id=project_id, environment_id=environment_id)
