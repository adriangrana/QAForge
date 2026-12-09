"""Trusted controlled-fixture result ingestion. No public import or live launcher."""
import json
import sys
from uuid import UUID

from psycopg.types.json import Jsonb

from . import m1_store as store
from . import m2_target_sessions as sessions
from .target_session import SessionIntent, approved_policy
from .lab_profile import profile_for
from .target_launch import MAX_PLAN_BYTES, LaunchPlan, decode_plan
from .target_report import MAX_REPORT_BYTES, normalize_report, report_digest
from .target_comparison import compare_reports
from .api_status_contract import check_status_contract


def import_controlled_report(intent, payload, *, start_path, max_pages, manifest=None):
    """Called only by trusted supervisor after its own successful browser exit."""
    with store.connect() as conn:
        env, target, row = sessions._lock(conn, intent)
        approval = approved_policy(intent, target)
        if (row is None or row["closed_at"] is None or row["close_reason"] != "completed"
                or type(max_pages) is not int or not 1 <= max_pages <= min(intent.max_requests, env["max_requests"])):
            raise ValueError("Completed bounded session required")
        if profile_for(target["origin"]) is not None and target["revoked_at"] is not None:
            raise ValueError("Revoked lab result cannot be published")
        claimed_digest = row.get("launch_manifest_sha256")
        if claimed_digest is not None:
            if (type(manifest) is not LaunchPlan or manifest.intent != intent
                    or manifest.digest != claimed_digest or manifest.start_path != start_path
                    or manifest.max_pages != max_pages):
                raise ValueError("Exact claimed launch manifest required")
        elif manifest is not None:
            raise ValueError("Historical unbound session cannot claim manifest provenance")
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


def compare_saved_reports(project_id, environment_id, baseline_id, candidate_id):
    """Read two exact, scoped persisted observations in one DB transaction."""
    with store.connect() as conn:
        rows = conn.execute(
            """SELECT r.*,s.project_id,s.environment_id,s.policy_sha256,s.max_requests,
                      s.seconds,s.requests_used,s.close_reason,t.origin,t.paths
               FROM target_static_reports r JOIN target_read_sessions s ON s.id=r.session_id
               JOIN target_read_policies t ON t.id=s.target_id
               WHERE s.project_id=%s AND s.environment_id=%s AND r.session_id IN (%s,%s)""",
            (project_id, environment_id, baseline_id, candidate_id)).fetchall()
    by_id = {row["session_id"]: row for row in rows}
    if baseline_id not in by_id or candidate_id not in by_id:
        return None
    return compare_reports(by_id[baseline_id], by_id[candidate_id])


def check_saved_status_contract(project_id, environment_id, session_id, raw):
    """Read only immutable scoped evidence; never contact the target."""
    with store.connect() as conn:
        row = conn.execute(
            """SELECT r.*,s.project_id,s.environment_id,s.target_id,s.policy_sha256,s.max_requests,
                      s.requests_used,s.close_reason,s.launch_manifest_sha256,t.origin,t.paths
               FROM target_static_reports r JOIN target_read_sessions s ON s.id=r.session_id
               JOIN target_read_policies t ON t.id=s.target_id
               WHERE s.project_id=%s AND s.environment_id=%s AND s.id=%s""",
            (project_id, environment_id, session_id)).fetchone()
    if row is None:
        return None
    return check_status_contract(row, raw)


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
                                          start_path=plan.start_path, max_pages=plan.max_pages, manifest=plan)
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
