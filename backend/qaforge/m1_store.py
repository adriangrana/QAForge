"""M1 slice: PostgreSQL storage for trusted, completed M0 fixture reports."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .project_policy import DEFAULT_PROJECT, FORM_SCOPE
from .form_contract import validate_suite
from .semantic import validate_graph
from .frontier import validate_worker_frontier
from .observation_policy import validate_completed_envelope

MAX_REPORT_BYTES = 512 * 1024
ORIGIN = "http://qaforge-demo.invalid"
URLS = {ORIGIN + path for path in ("/", "/catalog", "/status", "/broken")}


def connect():
    return psycopg.connect(
        host=os.environ["QAFORGE_DB_HOST"], dbname=os.environ["QAFORGE_DB_NAME"],
        user=os.environ["QAFORGE_DB_USER"], password=os.environ["QAFORGE_DB_PASSWORD"],
        connect_timeout=5, row_factory=dict_row,
        options="-c statement_timeout=5000",
    )


def migrate() -> None:
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716391)")
        conn.execute("CREATE TABLE IF NOT EXISTS qaforge_migrations (version integer PRIMARY KEY)")
        versions = {r["version"] for r in conn.execute("SELECT version FROM qaforge_migrations")}
        migrations = {1: "001_runs.sql", 2: "002_jobs.sql", 3: "003_evidence.sql", 4: "004_replays.sql", 5: "005_activity.sql", 6: "006_budgets.sql", 7: "007_projects.sql", 8: "008_forms.sql", 9: "009_frontier.sql", 10: "010_environments.sql", 11: "011_target_read_policies.sql", 12: "012_target_read_sessions.sql", 13: "013_target_static_reports.sql", 14: "014_target_manifest_binding.sql", 15: "015_fixture_saved_tests.sql", 16: "016_fixture_test_suites.sql", 17: "017_fixture_regression_baselines.sql", 18: "018_fixture_api_jobs.sql", 19: "019_fixture_api_contracts.sql", 20: "020_target_json_reports.sql"}
        if len(versions) > len(migrations) or versions != set(range(1, len(versions) + 1)):
            raise RuntimeError("Unsupported database schema version")
        for version, filename in migrations.items():
            if version not in versions:
                sql = (Path(__file__).parent / "migrations" / filename).read_text()
                conn.execute(sql)
                conn.execute("INSERT INTO qaforge_migrations (version) VALUES (%s)", (version,))


def validate_report(report: dict) -> bool:
    """Trusted local importer only, not a general upload/redaction interface."""
    if not isinstance(report, dict):
        raise ValueError("Expected report object")
    supervisor, worker = report.get("supervisor"), report.get("worker")
    if not isinstance(supervisor, dict) or not isinstance(worker, dict):
        raise ValueError("Expected supervised fixture envelope")
    if (supervisor.get("status") != "completed" or supervisor.get("returncode") != 0
            or worker.get("fixture") != "http-demo-v1" or worker.get("status") != "completed"
            or worker.get("sandbox_requested") is not True):
        raise ValueError("Only completed sandboxed M0 fixture runs are supported")
    defective = worker.get("defective")
    if type(defective) is not bool:
        raise ValueError("Missing fixture mode")
    states, edges, findings = (worker.get(k) for k in ("states", "transitions", "findings"))
    if not all(isinstance(value, list) for value in (states, edges, findings)):
        raise ValueError("Missing graph or findings")
    validate_completed_envelope(report, require_version=False)
    states, edges = validate_graph(worker)
    if "frontier" in worker:
        validate_worker_frontier(worker, completed=True)
    if "observations" in worker or "replay_path" in worker or "form_replay" in worker:
        raise ValueError("Replay result cannot be imported as full report")
    if not all(isinstance(s, dict) and isinstance(s.get("id"), str)
               and s.get("url") in URLS for s in states):
        raise ValueError("Invalid fixture states")
    ids = {s["id"] for s in states}
    if len(ids) != 4 or {s["url"] for s in states} != URLS:
        raise ValueError("Duplicate fixture states")
    if not all(isinstance(e, dict) and e.get("from") in ids and e.get("to") in ids
               and e.get("kind") == "verified_click" for e in edges):
        raise ValueError("Invalid fixture transitions")
    if len(findings) != (2 if defective else 0):
        raise ValueError("Unexpected fixture findings")
    if not all(isinstance(f, dict) and f.get("url") in URLS and f.get("state_id") in ids
               and f.get("classification") == "confirmed" for f in findings):
        raise ValueError("Invalid fixture finding")
    return defective


def insert_report(conn, run_id: UUID, report: dict, project_id: UUID = DEFAULT_PROJECT,
                  environment_id: UUID | None = None) -> None:
    defective = validate_report(report)
    environment_id = environment_id or project_id
    environment = conn.execute(
        "SELECT scope_version FROM fixture_environments WHERE project_id=%s AND id=%s",
        (project_id, environment_id),
    ).fetchone()
    if environment is None:
        raise ValueError("Environment not found in project")
    worker = report["worker"]
    if environment["scope_version"] == FORM_SCOPE:
        validate_suite(worker.get("form_suite"), worker.get("transport_audit"))
    elif "form_suite" in worker or worker.get("transport_audit", {}).get("form_posts", 0):
        raise ValueError("Form suite outside approved environment scope")
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(canonical.encode()) > MAX_REPORT_BYTES:
        raise ValueError("Report too large")
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    conn.execute(
        """INSERT INTO fixture_runs (id, report_sha256, defective, report, project_id, environment_id)
           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING""",
        (run_id, digest, defective, Jsonb(report), project_id, environment_id),
    )
    existing = conn.execute(
        "SELECT report_sha256,project_id,environment_id FROM fixture_runs WHERE id = %s", (run_id,)
    ).fetchone()
    if (existing["report_sha256"] != digest or existing["project_id"] != project_id
            or existing["environment_id"] != environment_id):
        raise ValueError("Run ID already exists with different content")

def import_report(run_id: UUID, report: dict) -> None:
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716392)")
        if conn.execute("SELECT 1 FROM fixture_jobs WHERE id=%s", (run_id,)).fetchone():
            raise ValueError("Job reports must be committed through the dispatcher")
        insert_report(conn, run_id, report)


def list_runs(limit: int, project_id: UUID | None = None, environment_id: UUID | None = None) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """SELECT id, project_id, environment_id, imported_at, defective, report_sha256,
                      report->'worker'->>'status' AS status,
                      jsonb_array_length(report->'worker'->'states') AS state_count,
                      jsonb_array_length(report->'worker'->'findings') AS finding_count,
                      COALESCE(jsonb_array_length(jsonb_path_query_array(report, '$.worker.form_suite.cases[*] ? (@.classification == "confirmed")')),0) AS form_finding_count
               FROM fixture_runs WHERE (%s::uuid IS NULL OR project_id=%s)
                 AND (%s::uuid IS NULL OR environment_id=%s)
               ORDER BY imported_at DESC, id DESC LIMIT %s""",
            (project_id, project_id, environment_id, environment_id, limit),
        ).fetchall()


def insight_reports(project_id: UUID, environment_id: UUID | None) -> list[dict]:
    from .m2_insights import WINDOW_LIMIT

    with connect() as conn:
        return conn.execute(
            """SELECT id,project_id,environment_id,imported_at,report FROM fixture_runs
               WHERE project_id=%s AND (%s::uuid IS NULL OR environment_id=%s)
               ORDER BY imported_at DESC,id DESC LIMIT %s""",
            (project_id, environment_id, environment_id, WINDOW_LIMIT + 1),
        ).fetchall()


def get_run(run_id: UUID) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "SELECT id, project_id, environment_id, imported_at, defective, report_sha256, report FROM fixture_runs WHERE id = %s",
            (run_id,),
        ).fetchone()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", type=UUID, default=None)
    args = parser.parse_args()
    run_id = args.run_id or uuid4()
    try:
        raw = sys.stdin.buffer.read(MAX_REPORT_BYTES + 1)
        if len(raw) > MAX_REPORT_BYTES:
            raise ValueError("Report too large")
        report = json.loads(raw.decode("utf-8-sig"))
        import_report(run_id, report)
    except (ValueError, TypeError, psycopg.Error):
        print("Fixture import rejected or database unavailable", file=sys.stderr)
        return 2
    print(str(run_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
