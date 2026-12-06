"""Disposable PostgreSQL launch-manifest control; never opens a network target."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
import os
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
    denied(lambda: check_manifest(raw, digest))
    denied(lambda: claim_manifest(raw, digest))
    denied(lambda: prepare(intent))
    denied(lambda: prepare(replace(fresh(), id=intent.id)))
    assert sessions.reserve(intent, ORIGIN + "/", "GET") == 1
    sessions.close(intent, "cancelled")
    denied(lambda: claim_manifest(raw, digest))
    assert not sessions.still_valid(intent, 1, ORIGIN + "/", "GET")
    # Only the claimed synthetic plan is emitted; host retains it as evidence,
    # not as a reusable launch permission.
    print(raw.decode("ascii"))
    print(digest)


if __name__ == "__main__":
    main()
