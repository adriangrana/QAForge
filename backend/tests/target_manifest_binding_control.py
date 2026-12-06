"""Native controlled observation check: the exact claimed digest is authoritative."""
from dataclasses import replace
from pathlib import Path
import sys

from qaforge import m1_store as store
from qaforge.m2_target_reports import import_controlled_report
from qaforge.target_egress import EgressBinding
from qaforge.target_launch import decode_plan


def main():
    plan = decode_plan(Path("/home/qaforge/qaforge-controlled-manifest.json").read_bytes(), sys.argv[1])
    with store.connect() as conn:
        session = conn.execute("SELECT * FROM target_read_sessions WHERE id=%s", (plan.intent.id,)).fetchone()
        existing = conn.execute("SELECT * FROM target_static_reports WHERE session_id=%s", (plan.intent.id,)).fetchone()
        assert session["launch_manifest_sha256"] == plan.digest and session["close_reason"] == "completed"
    payload = {key: existing["report"][key] for key in ("states", "observed_links", "stop_reason")}
    def ingest(manifest):
        return import_controlled_report(plan.intent, payload, start_path=plan.start_path,
                                        max_pages=plan.max_pages, manifest=manifest)
    assert ingest(plan) == existing
    alternative = replace(plan, binding=EgressBinding(plan.intent.target_id, plan.binding.policy, ("8.8.8.8",)))
    assert alternative.digest != plan.digest and alternative.intent == plan.intent
    for manifest in (None, alternative):
        try:
            ingest(manifest)
        except ValueError:
            pass
        else:
            raise AssertionError("Wrong launch manifest accepted")
    print("Durable manifest binding: exact report retry accepted; alternate and omitted plan denied")


if __name__ == "__main__":
    main()
