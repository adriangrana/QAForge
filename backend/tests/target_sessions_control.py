"""Trusted disposable PostgreSQL control; invoked by the host backup acceptance.

No DNS, TLS or HTTP traffic to the configured origins. Never run on an operator DB.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
import sys
import time
from uuid import UUID, uuid4

from qaforge import m1_store as store, m2_targets as targets, m2_target_sessions as sessions
from qaforge.project_policy import DEFAULT_PROJECT
from qaforge.target_session import SessionDenied, SessionIntent
from qaforge.target_gateway import AdmissionDenied, PinnedRequest
from qaforge.target_session_read import read_durable
from qaforge.target_transport import ReadResponse

ORIGIN = "https://example.com"


def denied(action):
    try:
        action()
    except SessionDenied:
        return
    raise AssertionError("Session operation was not denied")


def main():
    project, environment, target_id = map(UUID, sys.argv[1:4])
    assert project != DEFAULT_PROJECT and project == environment
    assert os.environ["QAFORGE_DB_NAME"] == "qaforge"
    with store.connect() as conn:
        target = conn.execute("SELECT * FROM target_read_policies WHERE id=%s", (target_id,)).fetchone()
        assert target is not None and target["project_id"] == project and target["environment_id"] == environment
        assert target["origin"] == ORIGIN and target["paths"] == ["/catalog"]
        assert target["max_requests"] == 3 and target["approved_at"] is not None
    intent = SessionIntent(uuid4(), project, environment, target_id, target["policy_sha256"], 3, 30)
    first = sessions.open_session(intent)
    assert first["requests_used"] == 0
    assert sessions.open_session(intent) == first
    denied(lambda: sessions.open_session(replace(intent, id=uuid4())))
    denied(lambda: sessions.open_session(replace(intent, max_requests=2)))
    denied(lambda: sessions.open_session(replace(intent, project_id=DEFAULT_PROJECT)))
    denied(lambda: sessions.reserve(intent, ORIGIN + "/outside", "GET"))
    denied(lambda: sessions.reserve(intent, ORIGIN + "/catalog", "POST"))
    assert sessions.open_session(intent)["requests_used"] == 0

    def attempt(_):
        try:
            return sessions.reserve(intent, ORIGIN + "/catalog", "GET")
        except SessionDenied:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(attempt, range(12)))
    assert sorted(x for x in outcomes if x is not None) == [1, 2, 3], outcomes
    snapshot = sessions.open_session(intent)
    assert snapshot["requests_used"] == 3 and snapshot["deadline_at"] == first["deadline_at"]
    denied(lambda: sessions.reserve(intent, ORIGIN + "/catalog", "GET"))
    assert sessions.still_valid(intent, 3, ORIGIN + "/catalog", "GET")
    assert not sessions.still_valid(intent, 4, ORIGIN + "/catalog", "GET")
    # Revocation must also stop release of an already reserved result.
    targets.change(project, environment, target_id, intent.policy_sha256, approve=False)
    assert not sessions.still_valid(intent, 3, ORIGIN + "/catalog", "GET")
    denied(lambda: sessions.reserve(intent, ORIGIN + "/catalog", "GET"))
    closed = sessions.close(intent, "cancelled")
    assert closed["requests_used"] == 3 and closed["close_reason"] == "cancelled"
    assert sessions.close(intent, "cancelled") == closed
    assert sessions.open_session(intent) == closed
    denied(lambda: sessions.close(intent, "completed"))

    def fresh(seconds=30, approved=True):
        tid = uuid4()
        draft = targets.create(project, environment, tid, ORIGIN, ["/catalog"], 2, 1)
        if approved:
            targets.change(project, environment, tid, draft["policy_sha256"], approve=True)
        return SessionIntent(uuid4(), project, environment, tid, draft["policy_sha256"], 2, seconds)

    draft = fresh(approved=False)
    denied(lambda: sessions.open_session(draft))
    cancellable = fresh()
    sessions.open_session(cancellable)
    # Compose the real durable ledger with a synthetic resolver/transport.
    # No public address is contacted and no raw response is persisted.
    dials = []
    def fixture_read(request):
        dials.append(request)
        return ReadResponse(200, b"<h1>fixture</h1>")
    def read_with(answers):
        return read_durable(cancellable, ORIGIN + "/catalog", reserve=sessions.reserve,
                            still_valid=sessions.still_valid, resolve=lambda _: answers,
                            transport=fixture_read)
    try:
        read_with(("127.0.0.1",))
    except AdmissionDenied:
        pass
    else:
        raise AssertionError("Unsafe DNS answer accepted")
    assert sessions.open_session(cancellable)["requests_used"] == 1 and not dials
    assert read_with(("1.1.1.1",)) == ReadResponse(200, b"<h1>fixture</h1>")
    assert dials == [PinnedRequest("example.com", "1.1.1.1", "/catalog")]
    assert sessions.open_session(cancellable)["requests_used"] == 2
    sessions.close(cancellable, "cancelled")
    assert not sessions.still_valid(cancellable, 2, ORIGIN + "/catalog", "GET")
    denied(lambda: sessions.reserve(cancellable, ORIGIN + "/catalog", "GET"))
    expiring = fresh(1)
    sessions.open_session(expiring)
    time.sleep(1.1)
    denied(lambda: sessions.reserve(expiring, ORIGIN + "/catalog", "GET"))
    assert sessions.open_session(expiring)["requests_used"] == 0
    sessions.close(expiring, "failed")
    # Synthetic accounting control, explicitly not browser or live-target evidence.
    from qaforge.m2_target_reports import import_controlled_report
    completed = fresh()
    sessions.open_fresh_session(completed)
    assert sessions.reserve(completed, ORIGIN + "/catalog", "GET") == 1
    sessions.close(completed, "completed")
    payload = {"states": [{"path": "/catalog", "http_status": 200, "outcome": "observed", "links_truncated": False}],
               "observed_links": [], "stop_reason": "frontier_exhausted"}
    first_report = import_controlled_report(completed, payload, start_path="/catalog", max_pages=2)
    assert import_controlled_report(completed, payload, start_path="/catalog", max_pages=2) == first_report
    print("Durable session controls passed: concurrent budget, idempotency, scope, revocation, cancellation, deadline and synthetic report")


if __name__ == "__main__":
    main()
