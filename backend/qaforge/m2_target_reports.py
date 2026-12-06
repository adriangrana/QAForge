"""Trusted controlled-fixture result ingestion. No public import or live launcher."""
import json
import sys
from uuid import UUID

from psycopg.types.json import Jsonb

from . import m1_store as store
from . import m2_target_sessions as sessions
from .target_session import SessionIntent, approved_policy
from .target_launch import MAX_PLAN_BYTES, decode_plan
from .target_report import MAX_REPORT_BYTES, normalize_report, report_digest


def import_controlled_report(intent, payload, *, start_path, max_pages):
    """Called only by trusted supervisor after its own successful browser exit."""
    with store.connect() as conn:
        env, target, row = sessions._lock(conn, intent)
        approval = approved_policy(intent, target)
        if (row is None or row["closed_at"] is None or row["close_reason"] != "completed"
                or type(max_pages) is not int or not 1 <= max_pages <= min(intent.max_requests, env["max_requests"])):
            raise ValueError("Completed bounded session required")
        report = normalize_report(payload, paths=approval.policy.scope.paths, start_path=start_path,
                                  max_pages=max_pages, requests_used=row["requests_used"])
        report.update(start_path=start_path, max_pages=max_pages, source_kind="controlled_fixture")
        digest = report_digest(report)
        conn.execute(
            """INSERT INTO target_static_reports (session_id,source_kind,report_sha256,report)
               VALUES (%s,'controlled_fixture',%s,%s) ON CONFLICT (session_id) DO NOTHING""",
            (intent.id, digest, Jsonb(report)))
        existing = conn.execute("SELECT * FROM target_static_reports WHERE session_id=%s", (intent.id,)).fetchone()
        if existing["report_sha256"] != digest or existing["report"] != report:
            raise ValueError("Session already has a different observation report")
        return existing


def list_reports(project_id, environment_id, limit):
    with store.connect() as conn:
        return conn.execute(
            """SELECT r.session_id,s.target_id,s.project_id,s.environment_id,t.origin,r.source_kind,r.imported_at,
                      r.report_sha256,r.report->>'stop_reason' AS stop_reason,
                      (r.report->>'observed_count')::int AS observed_count,
                      (r.report->>'unavailable_count')::int AS unavailable_count
               FROM target_static_reports r JOIN target_read_sessions s ON s.id=r.session_id
               JOIN target_read_policies t ON t.id=s.target_id
               WHERE s.project_id=%s AND s.environment_id=%s
               ORDER BY r.imported_at DESC,r.session_id DESC LIMIT %s""",
            (project_id, environment_id, limit)).fetchall()


def get_report(project_id, environment_id, session_id):
    with store.connect() as conn:
        return conn.execute(
            """SELECT r.*,s.project_id,s.environment_id,s.target_id,t.origin FROM target_static_reports r
               JOIN target_read_sessions s ON s.id=r.session_id
               JOIN target_read_policies t ON t.id=s.target_id
               WHERE s.project_id=%s AND s.environment_id=%s AND r.session_id=%s""",
            (project_id, environment_id, session_id)).fetchone()


def main():
    # Trusted local fixture harness only; no HTTP write route.
    if len(sys.argv) == 3 and sys.argv[1] == "manifest":
        limit = MAX_REPORT_BYTES + 2 * MAX_PLAN_BYTES
        raw = sys.stdin.buffer.read(limit + 1)
        if len(raw) > limit:
            raise SystemExit("Observation envelope too large")
        envelope = json.loads(raw)
        if type(envelope) is not dict or set(envelope) != {"plan", "payload"} or type(envelope["plan"]) is not str:
            raise SystemExit("Invalid observation envelope")
        plan = decode_plan(envelope["plan"].encode("ascii"), sys.argv[2])
        result = import_controlled_report(plan.intent, envelope["payload"],
                                          start_path=plan.start_path, max_pages=plan.max_pages)
        print("Controlled static report imported:", result["report_sha256"])
        return
    project, environment, target, session = map(UUID, sys.argv[1:5])
    intent = SessionIntent(session, project, environment, target, sys.argv[5], 2, 35)
    raw = sys.stdin.buffer.read(MAX_REPORT_BYTES + 1)
    if len(raw) > MAX_REPORT_BYTES:
        raise SystemExit("Observation payload too large")
    payload = json.loads(raw)
    result = import_controlled_report(intent, payload, start_path="/", max_pages=2)
    print("Controlled static report imported:", result["report_sha256"])


if __name__ == "__main__":
    main()
