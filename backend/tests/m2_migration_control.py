"""Trusted acceptance-only v9->v10->v11->v12->v13->v14->v15->v16->v17->v18->v19->v20 upgrade of a disposable separate database."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import UUID

from psycopg import errors, sql
from psycopg.types.json import Jsonb
from qaforge import m1_store as store
from qaforge.project_policy import DEFAULT_PROJECT


def rows(conn, table, column, value, strip_environment=False):
    # Table/column names come only from the fixed control list below.
    query = sql.SQL("SELECT to_jsonb(t){} AS row FROM {} t WHERE {}=%s").format(
        sql.SQL(" - 'environment_id'") if strip_environment else sql.SQL(""),
        sql.Identifier(table), sql.Identifier(column),
    )
    result = [item["row"] for item in conn.execute(query, (value,)).fetchall()]
    if table == "fixture_jobs":
        for row in result:
            # Browser rows must receive only the migration's default kind and NULL API fields.
            if "api_saved_contract_id" in row:
                assert row.pop("api_saved_contract_id") is None
            if "job_kind" in row:
                assert row.pop("job_kind") == "browser"
                for field in ("api_contract_sha256", "api_result", "api_result_sha256"):
                    assert row.pop(field) is None
    return result


def rows_in_new_schema(job_id):
    with store.connect() as conn:
        return rows(conn, "fixture_jobs", "id", job_id)[0]


def main():
    source_id = UUID(sys.argv[1])
    api_source_id = UUID(sys.argv[2]) if len(sys.argv) > 2 else None
    old_api_job = None
    old_api_events = []
    assert os.environ["QAFORGE_DB_NAME"] == "qaforge"
    tables = [
        ("fixture_projects", "id"),
        ("fixture_runs", "id"),
        ("fixture_evidence", "run_id"),
        ("fixture_jobs", "id"),
        ("fixture_job_events", "job_id"),
        ("fixture_job_activity", "job_id"),
    ]
    with store.connect() as conn:
        run = conn.execute("SELECT project_id,environment_id FROM fixture_runs WHERE id=%s", (source_id,)).fetchone()
        assert run and run["project_id"] != DEFAULT_PROJECT and run["environment_id"] == run["project_id"]
        project_id = run["project_id"]
        original = {}
        for table, column in tables:
            original[table] = rows(conn, table, column, project_id if table == "fixture_projects" else source_id,
                                   table in {"fixture_jobs", "fixture_runs"})
        assert len(original["fixture_runs"]) == len(original["fixture_jobs"]) == 1
        assert original["fixture_jobs"][0]["status"] == "completed"
        assert original["fixture_jobs"][0]["source_run_id"] is None
        assert len(original["fixture_evidence"]) == 3 and original["fixture_job_events"] and original["fixture_job_activity"]
        if api_source_id is not None:
            old_api_job = conn.execute("SELECT to_jsonb(j) - 'api_saved_contract_id' AS row FROM fixture_jobs j WHERE id=%s AND project_id=%s AND environment_id=%s AND job_kind='api_json' AND status='completed' AND api_saved_contract_id IS NULL", (api_source_id,project_id,project_id)).fetchone()["row"]
            from qaforge.api_json_job import validate_result, result_digest
            validate_result(old_api_job["api_result"],old_api_job["mode"],old_api_job["api_contract_sha256"])
            assert result_digest(old_api_job["api_result"]) == old_api_job["api_result_sha256"]
            old_api_events = rows(conn,"fixture_job_events","job_id",api_source_id)
            assert old_api_events

    os.environ["QAFORGE_DB_NAME"] = "qaforge_migration_control"
    migrations = sorted((Path(store.__file__).parent / "migrations").glob("*.sql"))
    assert [int(p.name[:3]) for p in migrations] == list(range(1, 21))
    with store.connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM pg_tables WHERE schemaname='public'").fetchone()["n"] == 0
        conn.execute("CREATE TABLE qaforge_migrations (version integer PRIMARY KEY)")
        for version, path in enumerate(migrations[:9], 1):
            conn.execute(path.read_text())
            conn.execute("INSERT INTO qaforge_migrations VALUES (%s)", (version,))
        for table, _ in tables:
            statement = sql.SQL("INSERT INTO {} SELECT (jsonb_populate_record(NULL::{}, %s)).*").format(
                sql.Identifier(table), sql.Identifier(table),
            )
            for row in original[table]:
                conn.execute(statement, (Jsonb(row),))

    # Exercise the v10->v11 transition separately on genuine historical data.
    with store.connect() as conn:
        conn.execute(migrations[9].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (10)")
        # A v10 workspace can also contain independently configured environments.
        existing_env = UUID("00000000-0000-4000-8000-000000000099")
        conn.execute(
            """INSERT INTO fixture_environments
               (id,project_id,name,is_default,scope_version,max_actions,max_states,max_requests,seconds)
               VALUES (%s,%s,'Existing v10 navigation',false,'http-demo-v1',12,4,8,15)""",
            (existing_env, project_id))
        before_envs = conn.execute("SELECT to_jsonb(e) AS row FROM fixture_environments e ORDER BY id").fetchall()
    # Seed a genuine v11 approval before adding the independent session ledger.
    from qaforge import m2_targets as targets
    from uuid import uuid4
    with store.connect() as conn:
        conn.execute(migrations[10].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (11)")
    target_id = uuid4()
    draft = targets.create(project_id, existing_env, target_id, "https://example.com", ["/catalog"], 3, 1)
    targets.change(project_id, existing_env, target_id, draft["policy_sha256"], approve=True)
    with store.connect() as conn:
        before_targets = conn.execute("SELECT to_jsonb(t) AS row FROM target_read_policies t ORDER BY id").fetchall()
    # Preserve a real v12 completed session across the new report-table migration.
    from qaforge import m2_target_sessions as sessions
    from qaforge.target_session import SessionIntent
    with store.connect() as conn:
        conn.execute(migrations[11].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (12)")
    intent = SessionIntent(uuid4(), project_id, existing_env, target_id, draft["policy_sha256"], 3, 10)
    sessions.open_fresh_session(intent)
    assert sessions.reserve(intent, "https://example.com/catalog", "GET") == 1
    sessions.close(intent, "completed")
    with store.connect() as conn:
        before_sessions = conn.execute("SELECT to_jsonb(s) AS row FROM target_read_sessions s ORDER BY id").fetchall()
    # Actual v13 observation is retained byte-for-byte; historical sessions must
    # not be retroactively assigned an invented launch digest.
    with store.connect() as conn:
        conn.execute(migrations[12].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (13)")
    from qaforge.m2_target_reports import import_controlled_report
    payload = {"states": [{"path": "/catalog", "http_status": 200, "outcome": "observed", "links_truncated": False}],
               "observed_links": [], "stop_reason": "frontier_exhausted"}
    historical_report = import_controlled_report(intent, payload, start_path="/catalog", max_pages=2)
    # Materialize a genuine saved test on schema 15 before adding suite tables.
    with store.connect() as conn:
        for version in (14, 15):
            conn.execute(migrations[version-1].read_text())
            conn.execute("INSERT INTO qaforge_migrations VALUES (%s)", (version,))
    from qaforge import m2_test_library as library
    candidates = library.list_library(project_id, project_id)["candidates"]
    assert candidates
    candidate = candidates[0]
    saved = library.save(project_id, project_id, candidate["source_run_id"], candidate["source_ref"])
    with store.connect() as conn:
        before_library = conn.execute("SELECT * FROM fixture_saved_tests").fetchall()
    # Preserve a v16 suite and actual queued replay identity without inventing a build label.
    from qaforge import m2_test_suites as suites, m1_jobs as jobs
    with store.connect() as conn:
        conn.execute(migrations[15].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (16)")
    suite = suites.create(project_id, project_id, uuid4(), "Historical suite", [saved["id"]])
    group_id = uuid4()
    with store.connect() as conn:
        jobs._lock(conn)
        # Reconstruct a real validated replay using the v16 insert shape:
        # the current queue deliberately requires v18 kind columns.
        verified, worker = library.read_saved(conn, project_id, project_id, saved["id"])
        ref = verified["source_ref"]
        plan = ({"kind": "form", **jobs.form_replay_plan(worker, ref[5:])}
                if ref.startswith("form:") else jobs.replay_plan(worker, ref))
        limits = conn.execute("SELECT max_actions,max_states,max_requests,seconds FROM fixture_environments WHERE id=%s",
                              (project_id,)).fetchone()
        job = conn.execute(
            """INSERT INTO fixture_jobs(id,idempotency_key,mode,status,source_run_id,source_state_id,replay_plan,
                                        max_actions,max_states,max_requests,seconds,project_id,environment_id)
               VALUES (%s,%s,'clean','queued',%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (uuid4(),uuid4(),verified["source_run_id"],ref,Jsonb(plan),
             *(limits[k] for k in ("max_actions","max_states","max_requests","seconds")),project_id,project_id)).fetchone()
        jobs._event(conn, job["id"], "queued", "operator_requested")
        conn.execute("INSERT INTO fixture_suite_runs(id,project_id,environment_id,suite_id,mode) VALUES (%s,%s,%s,%s,'clean')",
                     (group_id,project_id,project_id,suite["id"]))
        conn.execute("INSERT INTO fixture_suite_run_jobs(run_id,project_id,environment_id,suite_id,ordinal,test_id,job_id) VALUES (%s,%s,%s,%s,1,%s,%s)",
                     (group_id,project_id,project_id,suite["id"],saved["id"],job["id"]))
        before_groups = conn.execute("SELECT to_jsonb(r) AS row FROM fixture_suite_runs r").fetchall()
        before_job = conn.execute("SELECT to_jsonb(j) AS row FROM fixture_jobs j WHERE id=%s", (job["id"],)).fetchone()["row"]
    with store.connect() as conn:
        conn.execute(migrations[16].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (17)")
        conn.execute(migrations[17].read_text())
        conn.execute("INSERT INTO qaforge_migrations VALUES (18)")
        if old_api_job is not None:
            conn.execute("INSERT INTO fixture_jobs SELECT (jsonb_populate_record(NULL::fixture_jobs,%s)).*", (Jsonb(old_api_job),))
            for event in old_api_events:
                conn.execute("INSERT INTO fixture_job_events SELECT (jsonb_populate_record(NULL::fixture_job_events,%s)).*", (Jsonb(event),))
    store.migrate()
    store.migrate()  # idempotent
    historic = suites.workspace(project_id, project_id)["runs"][0]
    assert historic["id"] == group_id and historic["build_ref"] is None
    assert historic["items"][0]["job_id"] == job["id"]
    assert rows_in_new_schema(job["id"]) == before_job
    assert library.list_library(project_id, project_id)["items"] == [saved]
    with store.connect() as conn:
        for table, column in tables:
            current = rows(conn, table, column, project_id if table == "fixture_projects" else source_id,
                           table in {"fixture_jobs", "fixture_runs"})
            # Stable comparison for tables without an imposed order.
            import json
            canonical = lambda items: sorted(json.dumps(item, sort_keys=True) for item in items)
            assert canonical(current) == canonical(original[table]), table
        for table in ("fixture_jobs", "fixture_runs"):
            assert conn.execute(sql.SQL("SELECT environment_id FROM {} WHERE id=%s").format(sql.Identifier(table)),
                                (source_id,)).fetchone()["environment_id"] == project_id
        assert conn.execute("SELECT to_jsonb(s) - 'launch_manifest_sha256' AS row FROM target_read_sessions s ORDER BY id").fetchall() == before_sessions
        assert conn.execute("SELECT launch_manifest_sha256 FROM target_read_sessions WHERE id=%s", (intent.id,)).fetchone()["launch_manifest_sha256"] is None
        assert conn.execute("SELECT * FROM target_static_reports WHERE session_id=%s", (intent.id,)).fetchone() == historical_report
        assert conn.execute("SELECT * FROM fixture_saved_tests").fetchall() == before_library
        assert conn.execute("SELECT to_jsonb(r) - 'build_ref' AS row FROM fixture_suite_runs r").fetchall() == before_groups
        assert conn.execute("SELECT count(*) AS n FROM fixture_regression_baselines").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM fixture_api_contracts").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM target_json_reports").fetchone()["n"] == 0
        if old_api_job is not None:
            assert conn.execute("SELECT to_jsonb(j) - 'api_saved_contract_id' AS row FROM fixture_jobs j WHERE id=%s AND api_saved_contract_id IS NULL", (api_source_id,)).fetchone()["row"] == old_api_job
            assert sorted(map(str,rows(conn,"fixture_job_events","job_id",api_source_id))) == sorted(map(str,old_api_events))
        assert conn.execute("SELECT to_jsonb(t) AS row FROM target_read_policies t ORDER BY id").fetchall() == before_targets
        assert conn.execute("SELECT to_jsonb(e) AS row FROM fixture_environments e ORDER BY id").fetchall() == before_envs
        envs = conn.execute("SELECT * FROM fixture_environments ORDER BY id").fetchall()
        defaults = [e for e in envs if e["is_default"]]
        assert len(envs) == 3 and len(defaults) == 2 and all(e["id"] == e["project_id"] for e in defaults)
        assert next(e for e in envs if e["id"] == existing_env)["max_requests"] == 8
        assert next(e for e in envs if e["id"] == project_id)["scope_version"] == "http-demo-form-v1"
        assert {r["version"] for r in conn.execute("SELECT version FROM qaforge_migrations")} == set(range(1, 21))
    for table in ("fixture_jobs", "fixture_runs"):
        try:
            with store.connect() as conn:
                conn.execute(sql.SQL("UPDATE {} SET environment_id=%s WHERE id=%s").format(sql.Identifier(table)),
                             (DEFAULT_PROJECT, source_id))
        except errors.ForeignKeyViolation:
            pass
        else:
            raise AssertionError("cross-project environment foreign key not enforced")
    print("Schema 9 -> 10 -> 11 -> 12 -> 13 -> 14 -> 15 -> 16 -> 17 -> 18 -> 19 -> 20 migration control passed")


if __name__ == "__main__":
    main()
