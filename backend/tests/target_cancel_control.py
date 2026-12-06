"""Disposable PostgreSQL verification after the host cancelled a live browser."""
import os
import sys
from uuid import UUID

from qaforge import m1_store as store, m2_target_sessions as sessions
from qaforge.m2_target_reports import import_controlled_report
from qaforge.project_policy import DEFAULT_PROJECT
from qaforge.target_session import SessionDenied, SessionIntent


def main():
    project, environment, target, session = map(UUID, sys.argv[1:5])
    intent = SessionIntent(session, project, environment, target, sys.argv[5], 2, 35)
    assert project == environment and project != DEFAULT_PROJECT
    assert os.environ["QAFORGE_DB_NAME"] == "qaforge"
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM target_read_sessions WHERE id=%s", (session,)).fetchone()
        assert row is not None and row["target_id"] == target
        assert row["close_reason"] == "cancelled" and row["closed_at"] is not None
        assert row["requests_used"] == 1
        assert conn.execute("SELECT session_id FROM target_static_reports WHERE session_id=%s", (session,)).fetchone() is None
    assert not sessions.still_valid(intent, 1, "https://example.com/", "GET")
    for action in (lambda: sessions.reserve(intent, "https://example.com/catalog", "GET"),
                   lambda: sessions.open_fresh_session(intent),
                   lambda: sessions.close(intent, "completed")):
        try:
            action()
        except SessionDenied:
            pass
        else:
            raise AssertionError("Cancelled session operation allowed")
    assert sessions.close(intent, "cancelled") == row
    try:
        import_controlled_report(intent, {"states": [], "observed_links": [], "stop_reason": "deadline"},
                                 start_path="/", max_pages=2)
    except ValueError:
        pass
    else:
        raise AssertionError("Cancelled report import allowed")
    print("Cancelled session is terminal; no new reads, relaunch or successful report")


if __name__ == "__main__":
    main()
