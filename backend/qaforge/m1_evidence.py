"""Trusted fixture evidence ingestion; no filesystem paths accepted by HTTP."""
import argparse
import base64
import hashlib
import json
import re
import sys
from uuid import UUID

import psycopg

from . import m1_store as store

MAX_PNG = 512 * 1024
MAX_BUNDLE = 3 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def ingest(run_id: UUID, items: list) -> None:
    if not isinstance(items, list) or len(items) > 3:
        raise ValueError("Invalid evidence bundle")
    with store.connect() as conn:
        row = conn.execute("SELECT report FROM fixture_runs WHERE id=%s FOR UPDATE",
                           (run_id,)).fetchone()
        if row is None:
            raise ValueError("Run not found")
        expected = {}
        worker = row["report"]["worker"]
        findings = worker["findings"] + worker.get("form_suite", {}).get("cases", [])
        for finding in findings:
            for item in finding.get("evidence", []):
                if item.get("kind") == "fixture_screenshot":
                    expected[item["sha256"]] = item["bytes"]
        verified = {}
        for item in items:
            if not isinstance(item, dict) or set(item) != {"sha256", "base64"}:
                raise ValueError("Invalid evidence item")
            digest = item["sha256"]
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("Invalid digest")
            if digest not in expected or digest in verified:
                raise ValueError("Unreferenced or duplicate artifact")
            raw = base64.b64decode(item["base64"], validate=True)
            if (not raw.startswith(PNG_SIGNATURE) or not 8 <= len(raw) <= MAX_PNG
                    or len(raw) != expected[digest]
                    or hashlib.sha256(raw).hexdigest() != digest):
                raise ValueError("Evidence integrity mismatch")
            verified[digest] = raw
        if set(verified) != set(expected):
            raise ValueError("Incomplete bundle")
        for digest, raw in verified.items():
            conn.execute(
                """INSERT INTO fixture_evidence(run_id,sha256,png) VALUES (%s,%s,%s)
                   ON CONFLICT (run_id,sha256) DO NOTHING""",
                (run_id, digest, raw),
            )


def get_png(run_id: UUID, digest: str) -> bytes | None:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None
    with store.connect() as conn:
        row = conn.execute(
            "SELECT png FROM fixture_evidence WHERE run_id=%s AND sha256=%s",
            (run_id, digest),
        ).fetchone()
        if row is None:
            return None
        raw = bytes(row["png"])
        if hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("Stored artifact integrity mismatch")
        return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", type=UUID)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(MAX_BUNDLE + 1)
        if len(raw) > MAX_BUNDLE:
            raise ValueError("Evidence bundle too large")
        ingest(args.run_id, json.loads(raw.decode("utf-8-sig")))
    except (ValueError, TypeError, KeyError, psycopg.Error):
        print("Evidence import rejected or database unavailable", file=sys.stderr)
        return 2
    print("Evidence bundle verified and stored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
