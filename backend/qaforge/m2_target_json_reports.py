"""Trusted controlled JSON evidence importer and scoped read-only history.

Only the trusted host calls import after verified completion and cleanup.
Manifest bytes are retained privately for deterministic validation, not exposed
by read endpoints. No HTTP write endpoint and no new execution authority.
"""
from psycopg.types.json import Jsonb
from . import m1_store as store, m2_target_sessions as sessions
from .target_json_launch import JsonLaunchPlan, decode_json_plan
from .target_json_report import validate_report, report_digest
from .target_session import approved_policy


def import_report(plan, payload, *, cleanup_verified):
    if type(plan) is not JsonLaunchPlan or cleanup_verified is not True:
        raise ValueError("Exact JSON manifest and verified cleanup required")
    with store.connect() as conn:
        _,target,row=sessions._lock(conn,plan.intent)
        approval=approved_policy(plan.intent,target)
        if (row is None or row["closed_at"] is None or row["close_reason"]!="completed"
            or row["launch_manifest_sha256"]!=plan.digest or approval.policy.digest!=plan.probe.binding.policy.digest
            or conn.execute("SELECT session_id FROM target_static_reports WHERE session_id=%s",(plan.intent.id,)).fetchone()):
            raise ValueError("Completed exact JSON session required")
        report=validate_report(plan,payload,row["requests_used"])
        digest=report_digest(report)
        raw=plan.encode().decode("ascii")
        conn.execute("""INSERT INTO target_json_reports(session_id,source_kind,launch_manifest,report_sha256,report)
            VALUES (%s,'controlled_tls_fixture',%s,%s,%s) ON CONFLICT(session_id) DO NOTHING""",
            (plan.intent.id,raw,digest,Jsonb(report)))
        existing=conn.execute("SELECT * FROM target_json_reports WHERE session_id=%s",(plan.intent.id,)).fetchone()
        if existing["launch_manifest"]!=raw or existing["report_sha256"]!=digest or existing["report"]!=report:
            raise ValueError("Different JSON report already saved")
        return _public(existing)


def _public(row):
    return {key: value for key,value in row.items() if key!="launch_manifest"}


_QUERY="""SELECT r.*,s.project_id,s.environment_id,s.target_id,s.policy_sha256,s.max_requests,
s.seconds,s.requests_used,s.close_reason,s.launch_manifest_sha256,t.origin,t.paths,t.max_requests AS policy_max_requests
FROM target_json_reports r JOIN target_read_sessions s ON s.id=r.session_id
JOIN target_read_policies t ON t.id=s.target_id"""


def _checked(row):
    plan=decode_json_plan(row["launch_manifest"].encode("ascii"),row["launch_manifest_sha256"])
    i=plan.intent
    if (row["source_kind"]!="controlled_tls_fixture" or row["close_reason"]!="completed"
        or any(row[k]!=getattr(i,k) for k in ("project_id","environment_id","target_id","policy_sha256","max_requests","seconds"))
        or row["session_id"]!=i.id or row["origin"]!=plan.probe.binding.policy.scope.origin
        or set(row["paths"])!=set(plan.paths) or row["policy_max_requests"]!=plan.probe.binding.policy.max_requests):
        raise ValueError("Stored JSON evidence scope mismatch")
    report=validate_report(plan,row["report"],row["requests_used"])
    if report_digest(report)!=row["report_sha256"]:
        raise ValueError("Stored JSON evidence digest mismatch")
    return {key:row[key] for key in ("session_id","project_id","environment_id","target_id","origin","source_kind",
                                     "launch_manifest_sha256","report_sha256","imported_at","report")}


def list_reports(project_id,environment_id,limit):
    with store.connect() as conn:
        rows=conn.execute(_QUERY+""" WHERE s.project_id=%s AND s.environment_id=%s
            ORDER BY r.imported_at DESC,r.session_id DESC LIMIT %s""",(project_id,environment_id,limit)).fetchall()
    return [_checked(row) for row in rows]


def get_report(project_id,environment_id,session_id):
    with store.connect() as conn:
        row=conn.execute(_QUERY+" WHERE s.project_id=%s AND s.environment_id=%s AND s.id=%s",
                         (project_id,environment_id,session_id)).fetchone()
    return None if row is None else _checked(row)
