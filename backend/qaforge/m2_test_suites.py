"""Immutable fixture suites and atomic queue groups. No new browser authority."""
from . import m1_store as store, m1_jobs as jobs, m2_test_library as library
from .suite_model import MAX_SUITES, RUN_WINDOW, validate_members, summarize
from uuid import uuid4
from .regression_model import validate_build_ref
from .test_library_model import digest


def _members(conn, suite):
    return conn.execute(
        """SELECT m.ordinal,m.test_id,t.source_run_id,t.source_ref,t.plan_sha256
           FROM fixture_suite_members m JOIN fixture_saved_tests t ON t.id=m.test_id
           WHERE m.suite_id=%s ORDER BY m.ordinal""", (suite["id"],)).fetchall()


def _suite(conn, project, env, suite_id):
    row = conn.execute("SELECT * FROM fixture_test_suites WHERE project_id=%s AND environment_id=%s AND id=%s",
                       (project, env, suite_id)).fetchone()
    if row is None:
        raise library.Missing("Suite not found")
    return row


def create(project, env, key, name, test_ids):
    validate_members(name, test_ids)
    if not key.int:
        raise ValueError("Invalid suite ID")
    with store.connect() as conn:
        jobs._lock(conn)  # serialize global suite IDs and name uniqueness checks
        if not conn.execute("SELECT id FROM fixture_environments WHERE project_id=%s AND id=%s FOR UPDATE",
                            (project, env)).fetchone():
            raise library.Missing("Environment not found")
        existing = conn.execute("SELECT * FROM fixture_test_suites WHERE id=%s", (key,)).fetchone()
        if existing:
            if (existing["project_id"] != project or existing["environment_id"] != env or existing["name"] != name
                    or [m["test_id"] for m in _members(conn, existing)] != test_ids):
                raise library.Conflict("Suite key already used")
            return {**existing, "members": _members(conn, existing)}
        count = conn.execute("SELECT count(*) AS n FROM fixture_test_suites WHERE project_id=%s AND environment_id=%s",
                             (project, env)).fetchone()["n"]
        if count >= MAX_SUITES or conn.execute(
                "SELECT 1 FROM fixture_test_suites WHERE project_id=%s AND environment_id=%s AND lower(name)=lower(%s)",
                (project, env, name)).fetchone():
            raise library.Conflict("Suite limit or name conflict")
        for test_id in test_ids:
            library.read_saved(conn, project, env, test_id)
        suite = conn.execute(
            "INSERT INTO fixture_test_suites(id,project_id,environment_id,name) VALUES (%s,%s,%s,%s) RETURNING *",
            (key, project, env, name)).fetchone()
        for ordinal, test_id in enumerate(test_ids, 1):
            conn.execute(
                "INSERT INTO fixture_suite_members(suite_id,project_id,environment_id,ordinal,test_id) VALUES (%s,%s,%s,%s,%s)",
                (key, project, env, ordinal, test_id))
        return {**suite, "members": _members(conn, suite)}


def _run_view(conn, run):
    items = conn.execute(
        """SELECT m.ordinal,m.test_id,m.job_id,j.status,j.replay_result,j.failure_code,j.source_run_id,j.source_state_id,
                  t.source_run_id AS expected_run,t.source_ref AS expected_ref,j.mode,
                  j.max_actions,j.max_states,j.max_requests,j.seconds,j.replay_plan,
                  t.plan_sha256,t.source_report_sha256
           FROM fixture_suite_run_jobs m JOIN fixture_jobs j ON j.id=m.job_id
           JOIN fixture_saved_tests t ON t.id=m.test_id
           WHERE m.run_id=%s ORDER BY m.ordinal""", (run["id"],)).fetchall()
    suite = _suite(conn, run["project_id"], run["environment_id"], run["suite_id"])
    members = _members(conn, suite)
    if [(i["ordinal"],i["test_id"]) for i in items] != [(m["ordinal"],m["test_id"]) for m in members]:
        raise ValueError("Incomplete suite execution identity")
    for item in items:
        if (item.pop("expected_run") != item["source_run_id"] or item.pop("expected_ref") != item["source_state_id"]
                or item.pop("mode") != run["mode"]
                or digest(item.pop("replay_plan")) != item["plan_sha256"]):
            raise ValueError("Suite job provenance mismatch")
    return {**run, "suite_name": suite["name"], "items": items, **summarize(items)}


def launch(project, env, suite_id, key, mode, build_ref=None):
    validate_build_ref(build_ref)
    if not key.int or mode not in ("clean","defective"):
        raise ValueError("Invalid suite execution")
    with store.connect() as conn:
        jobs._lock(conn)
        jobs._expire(conn)
        suite = _suite(conn, project, env, suite_id)
        existing = conn.execute("SELECT * FROM fixture_suite_runs WHERE id=%s", (key,)).fetchone()
        if existing:
            if any(existing[k] != v for k,v in (("project_id",project),("environment_id",env),("suite_id",suite_id),("mode",mode),("build_ref",build_ref))):
                raise library.Conflict("Suite execution key already used")
            return _run_view(conn, existing)
        members = _members(conn, suite)
        if not members:
            raise ValueError("Empty suite")
        # All members are validated and queued inside the same transaction. Any
        # queue-capacity, scope or provenance failure rolls back the entire group.
        saved = [library.read_saved(conn, project, env, m["test_id"])[0] for m in members]
        run = conn.execute(
            "INSERT INTO fixture_suite_runs(id,project_id,environment_id,suite_id,mode,build_ref) VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
            (key, project, env, suite_id, mode, build_ref)).fetchone()
        for m, test in zip(members, saved):
            job = jobs._enqueue_locked(conn, uuid4(), mode, source_run_id=test["source_run_id"],
                                       source_state_id=test["source_ref"], project_id=project, environment_id=env)
            conn.execute(
                """INSERT INTO fixture_suite_run_jobs(run_id,project_id,environment_id,suite_id,ordinal,test_id,job_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""", (key,project,env,suite_id,m["ordinal"],m["test_id"],job["id"]))
        return _run_view(conn, run)


def workspace(project, env):
    with store.connect() as conn:
        jobs._lock(conn)
        jobs._expire(conn)
        suites = conn.execute(
            "SELECT * FROM fixture_test_suites WHERE project_id=%s AND environment_id=%s ORDER BY created_at DESC,id DESC LIMIT %s",
            (project,env,MAX_SUITES)).fetchall()
        runs = conn.execute(
            "SELECT * FROM fixture_suite_runs WHERE project_id=%s AND environment_id=%s ORDER BY created_at DESC,id DESC LIMIT %s",
            (project,env,RUN_WINDOW+1)).fetchall()
        return {"project_id":project,"environment_id":env,"suites":[{**s,"members":_members(conn,s)} for s in suites],
                "runs":[_run_view(conn,r) for r in runs[:RUN_WINDOW]],"run_window":RUN_WINDOW,
                "run_window_truncated":len(runs)>RUN_WINDOW}
