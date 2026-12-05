"""Read-only proof for pruning a completed local full-run artifact copy.

No database deletion, no filesystem access, and no new HTTP endpoint.
The trusted host must independently verify its local files and container state.
"""
import argparse
import hashlib
import json
import re
import sys
from uuid import UUID

import psycopg

from . import m1_store as store


def canonical_digest(report):
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    if len(encoded) > store.MAX_REPORT_BYTES:
        raise ValueError("Report too large")
    return hashlib.sha256(encoded).hexdigest()


def inspect_copy(run_id: UUID, report: dict, min_age_days: int):
    def retain(reason):
        return {"eligible": False, "reason": reason, "files": []}

    if type(min_age_days) is not int or not 1 <= min_age_days <= 3650:
        raise ValueError("Invalid retention age")
    try:
        store.validate_report(report)
        digest = canonical_digest(report)
    except (ValueError, TypeError, KeyError):
        return retain("not_completed_full_report")

    with store.connect() as conn:
        # The host also owns the project mutex throughout this check and any
        # subsequent pruning. No supported operation deletes a persisted run.
        conn.execute("SET TRANSACTION READ ONLY")
        row = conn.execute(
            """SELECT r.report, r.report_sha256,
                      (j.updated_at <= clock_timestamp() - (%s * interval '1 day')) AS old_enough
               FROM fixture_runs r JOIN fixture_jobs j ON j.id=r.id AND j.project_id=r.project_id AND j.environment_id=r.environment_id
               WHERE r.id=%s AND j.status='completed' AND j.source_run_id IS NULL
                     AND j.replay_plan IS NULL AND j.lease_token IS NULL""",
            (min_age_days, run_id),
        ).fetchone()
        if row is None:
            return retain("not_committed_full_job")
        if not row["old_enough"]:
            return retain("retention_age_not_reached")
        if (row["report_sha256"] != digest or canonical_digest(row["report"]) != digest
                or row["report"] != report):
            return retain("report_mismatch")

        expected = {}
        worker = report["worker"]
        for finding in worker["findings"] + worker.get("form_suite", {}).get("cases", []):
            for item in finding.get("evidence", []):
                path = item["file"]
                if (not re.fullmatch(r"http-evidence-[A-Za-z0-9_-]+/[a-f0-9]{64}\.png", path)
                        or path in expected):
                    return retain("unapproved_evidence_manifest")
                expected[path] = {"path": path, "sha256": item["sha256"], "bytes": item["bytes"]}
        rows = conn.execute("SELECT sha256,png FROM fixture_evidence WHERE run_id=%s LIMIT 4",
                            (run_id,)).fetchall()
        stored = {r["sha256"]: bytes(r["png"]) for r in rows}
        if set(stored) != {item["sha256"] for item in expected.values()}:
            return retain("evidence_bundle_not_backed_up")
        for item in expected.values():
            data = stored[item["sha256"]]
            if (len(data) != item["bytes"] or not data.startswith(b"\x89PNG\r\n\x1a\n")
                    or hashlib.sha256(data).hexdigest() != item["sha256"]):
                return retain("stored_evidence_integrity_failed")
        return {"eligible": True, "reason": "verified_database_copy",
                "files": sorted(expected.values(), key=lambda item: item["path"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", type=UUID)
    parser.add_argument("--min-age-days", type=int, default=30)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(store.MAX_REPORT_BYTES + 1)
        if len(raw) > store.MAX_REPORT_BYTES:
            raise ValueError("Report too large")
        result = inspect_copy(args.run_id, json.loads(raw.decode("utf-8-sig")), args.min_age_days)
    except (ValueError, TypeError, KeyError):
        print("Retention proof rejected", file=sys.stderr)
        return 2
    except psycopg.Error:
        print("Retention proof database unavailable", file=sys.stderr)
        return 3
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
