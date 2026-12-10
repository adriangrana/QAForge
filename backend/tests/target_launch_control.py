"""Disposable PostgreSQL launch-manifest control; never opens a network target."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
import json
import os
import subprocess
import sys
from uuid import UUID, uuid4

from qaforge import m1_store as store, m2_targets as targets, m2_target_sessions as sessions
from qaforge.m2_target_launch import prepare_manifest, check_manifest, claim_manifest
from qaforge.project_policy import DEFAULT_PROJECT
from qaforge.target_session import SessionIntent

ORIGIN = "https://example.com"


def denied(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Launch operation was not denied")


def main():
    project = UUID(sys.argv[1])
    assert project != DEFAULT_PROJECT and os.environ["QAFORGE_DB_NAME"] == "qaforge"

    def fresh(approved=True):
        target = targets.create(project, project, uuid4(), ORIGIN, ["/", "/catalog"], 3, 1)
        if approved:
            targets.change(project, project, target["id"], target["policy_sha256"], approve=True)
        return SessionIntent(uuid4(), project, project, target["id"], target["policy_sha256"], 3, 10)

    def prepare(intent, **patch):
        return prepare_manifest(intent, **{"addresses": ("1.1.1.1", "8.8.8.8"), "start_path": "/",
                                         "max_pages": 2, "confirmed": True, **patch})

    # Exercise the actual trusted host CLI against the disposable DB.
    cli_intent = fresh()
    request = {"session_id": str(cli_intent.id), "project_id": str(project),
               "environment_id": str(project), "target_id": str(cli_intent.target_id),
               "policy_sha256": cli_intent.policy_sha256, "max_requests": 3, "seconds": 10,
               "addresses": ["1.1.1.1"], "start_path": "/", "max_pages": 2, "confirmed": True}

    def cli(args, body):
        return subprocess.run([sys.executable, "-m", "qaforge.m2_target_launch", *args],
                              input=body, capture_output=True, timeout=15)

    prepared = cli(["prepare"], json.dumps(request).encode("ascii"))
    assert prepared.returncode == 0 and not prepared.stderr
    cli_raw, cli_digest = prepared.stdout.splitlines()
    assert check_manifest(cli_raw, cli_digest.decode("ascii")).intent == cli_intent
    verified = cli(["check", cli_digest.decode("ascii")], cli_raw + b"\r\n")
    assert verified.returncode == 0 and b"preflight only" in verified.stdout
    assert cli(["check", "0"*64], cli_raw).returncode == 2
    assert cli(["claim"], cli_raw).returncode == 2
    assert cli(["receipt", cli_digest.decode("ascii")], cli_raw).returncode == 2
    assert cli(["prepare"], json.dumps({**request, "confirmed": False}).encode("ascii")).returncode == 2
    assert cli(["prepare"], b'{"confirmed":true,' + json.dumps(request).encode("ascii")[1:]).returncode == 2
    with store.connect() as conn:
        assert conn.execute("SELECT id FROM target_read_sessions WHERE target_id=%s", (cli_intent.target_id,)).fetchone() is None

    intent = fresh()
    plan = prepare(intent)
    raw, digest = plan.encode(), plan.digest
    assert check_manifest(raw, digest) == plan
    # Preparation and inspection do not start a session, timer or consume budget.
    with store.connect() as conn:
        assert conn.execute("SELECT id FROM target_read_sessions WHERE target_id=%s", (intent.target_id,)).fetchone() is None
    denied(lambda: prepare(intent, confirmed=False))
    denied(lambda: prepare(intent, addresses=("127.0.0.1",)))
    denied(lambda: prepare(intent, start_path="/outside"))
    denied(lambda: check_manifest(raw + b" ", digest))
    denied(lambda: claim_manifest(raw, "0"*64))
    denied(lambda: prepare(fresh(approved=False)))

    revoked = fresh()
    revoked_plan = prepare(revoked)
    targets.change(project, project, revoked.target_id, revoked.policy_sha256, approve=False)
    denied(lambda: check_manifest(revoked_plan.encode(), revoked_plan.digest))
    denied(lambda: claim_manifest(revoked_plan.encode(), revoked_plan.digest))
    stale_intent = fresh()
    stale_plan = prepare(stale_intent)
    stale = replace(stale_plan, prepared_at=stale_plan.prepared_at-timedelta(minutes=6),
                    valid_until=stale_plan.valid_until-timedelta(minutes=6))
    denied(lambda: claim_manifest(stale.encode(), stale.digest))

    # Concurrent identical claim: exactly one DB transaction creates the session.
    def claim(_):
        try:
            return claim_manifest(raw, digest)[1]
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = [row for row in pool.map(claim, range(2)) if row is not None]
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == intent.id and row["requests_used"] == 0 and row["closed_at"] is None
    assert row["launch_manifest_sha256"] == digest
    denied(lambda: check_manifest(raw, digest))
    denied(lambda: claim_manifest(raw, digest))
    denied(lambda: prepare(intent))
    denied(lambda: prepare(replace(fresh(), id=intent.id)))
    alternate = replace(plan, start_path="/catalog")
    assert alternate.digest != plan.digest and alternate.intent == intent
    denied(lambda: sessions.read_static_receipt(plan))
    assert cli(["receipt", digest], raw).returncode == 2
    denied(lambda: sessions.reserve_static(alternate, ORIGIN + "/", "GET"))
    denied(lambda: sessions.reserve_static(plan, ORIGIN + "/outside", "GET"))
    assert sessions.reserve_static(plan, ORIGIN + "/", "GET") == 1
    assert sessions.still_valid_static(plan, 1, ORIGIN + "/", "GET")
    assert not sessions.still_valid_static(alternate, 1, ORIGIN + "/", "GET")
    assert not sessions.still_valid_static(plan, True, ORIGIN + "/", "GET")
    assert sessions.reserve_static(plan, ORIGIN + "/catalog", "GET") == 2
    assert not sessions.still_valid_static(plan, 1, ORIGIN + "/", "GET")
    assert sessions.still_valid_static(plan, 2, ORIGIN + "/catalog", "GET")
    sessions.close(intent, "cancelled")
    denied(lambda: claim_manifest(raw, digest))
    assert not sessions.still_valid(intent, 1, ORIGIN + "/", "GET")
    assert not sessions.still_valid_static(plan, 2, ORIGIN + "/catalog", "GET")
    denied(lambda: sessions.reserve_static(plan, ORIGIN + "/", "GET"))
    denied(lambda: sessions.read_static_receipt(alternate))
    assert sessions.read_static_receipt(plan) == {
        "schema": "qaforge-static-broker-receipt-v1", "session_id": str(intent.id),
        "manifest_sha256": digest, "requests_used": 2, "close_reason": "cancelled"}
    denied(lambda: sessions.read_static_receipt(prepare(fresh())))
    for wrong_raw, wrong_digest in ((raw, "0"*64), (alternate.encode(), alternate.digest),
                                    (raw+b" ", digest)):
        rejected = cli(["receipt", wrong_digest], wrong_raw)
        assert rejected.returncode == 2 and not rejected.stdout
    # Repeated trusted reads never consume a reservation or change the closed row.
    expected_receipt = sessions.read_static_receipt(plan)
    for _ in range(2):
        observed = cli(["receipt", digest], raw)
        assert observed.returncode == 0 and not observed.stderr
        assert json.loads(observed.stdout) == expected_receipt
    assert sessions.read_static_receipt(plan) == expected_receipt
    # Only the claimed synthetic plan is emitted; host retains it as evidence,
    # not as a reusable launch permission.
    print(raw.decode("ascii"))
    print(digest)


if __name__ == "__main__":
    main()
