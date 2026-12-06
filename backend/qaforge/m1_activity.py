"""Trusted dispatcher activity ingestion; browser never connects to this store."""
import argparse
import json
import sys
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from . import m1_store as store
from . import m1_jobs as jobs
from .activity import MAX_EVENTS, MAX_INPUT, FORM_KINDS, SEMANTIC_KINDS, validate
from .form_contract import FORM_SCOPE


def ingest(job_id, token, items):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_EVENTS:
        raise ValueError("Invalid activity batch")
    with store.connect() as conn:
        jobs._lock(conn)
        jobs._expire(conn)
        row = conn.execute("SELECT status,lease_token,max_actions,replay_plan,job_kind, (SELECT scope_version FROM fixture_projects WHERE id=fixture_jobs.project_id) AS scope_version FROM fixture_jobs WHERE id=%s",
                           (job_id,)).fetchone()
        if not row or row["job_kind"] != "browser" or row["status"] not in {"running","cancelling"} or row["lease_token"] != token:
            raise ValueError("Stale activity lease")
        existing = conn.execute(
            "SELECT sequence,payload FROM fixture_job_activity WHERE job_id=%s ORDER BY sequence",
            (job_id,)).fetchall()
        prior = [r["payload"] for r in existing]
        for index, event in enumerate(items, 1):
            validate(event)
            if event["kind"] in FORM_KINDS and (row["scope_version"] != FORM_SCOPE or (row["replay_plan"] is not None and row["replay_plan"].get("kind") != "form")):
                raise ValueError("Form activity outside approved scope")
            if event["kind"] in SEMANTIC_KINDS and row["replay_plan"] is not None:
                raise ValueError("Semantic activity outside full exploration")
            if event['actions'] > row['max_actions']:
                raise ValueError('Activity exceeds job action budget')
            if event["sequence"] != index:
                raise ValueError("Non-contiguous activity")
            if index > 1 and (event["actions"] < items[index-2]["actions"]
                              or items[index-2]["kind"] == "run_finished"):
                raise ValueError("Invalid activity order")
        if len(items) < len(prior) or items[:len(prior)] != prior:
            raise ValueError("Activity history changed")
        for event in items[len(prior):]:
            conn.execute(
                "INSERT INTO fixture_job_activity(job_id,sequence,payload) VALUES (%s,%s,%s)",
                (job_id,event["sequence"],Jsonb(event)))
    return len(items)


def list_activity(job_id, after):
    with store.connect() as conn:
        if not conn.execute("SELECT 1 FROM fixture_jobs WHERE id=%s",(job_id,)).fetchone():
            return None
        rows = conn.execute(
            """SELECT payload,received_at FROM fixture_job_activity
               WHERE job_id=%s AND sequence>%s ORDER BY sequence LIMIT 100""",
            (job_id,after)).fetchall()
        return [{**row["payload"],"received_at":row["received_at"]} for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id",type=UUID)
    parser.add_argument("token",type=UUID)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT+1)
        if len(raw)>MAX_INPUT:
            raise ValueError("Activity batch too large")
        count=ingest(args.id,args.token,json.loads(raw.decode("utf-8-sig")))
    except (ValueError,TypeError,KeyError,psycopg.Error):
        print("Activity ingestion rejected or database unavailable",file=sys.stderr)
        return 2
    print(count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
