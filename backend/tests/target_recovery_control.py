"""Trusted disposable DB checks around an interrupted controlled session."""
import os
import sys
from uuid import UUID

from qaforge import m1_store as store, m2_target_sessions as sessions
from qaforge.project_policy import DEFAULT_PROJECT
from qaforge.target_session import SessionDenied, SessionIntent


def main():
    phase = sys.argv[1]
    project, environment, target, session = map(UUID, sys.argv[2:6])
    intent = SessionIntent(session, project, environment, target, sys.argv[6], 2, 20)
    digest = sys.argv[7]
    assert project == environment and project != DEFAULT_PROJECT
    assert os.environ["QAFORGE_DB_NAME"] == "qaforge"
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM target_read_sessions WHERE id=%s", (session,)).fetchone()
        assert row is not None and row["target_id"] == target and row["launch_manifest_sha256"] == digest
        assert row["requests_used"] == 1
        assert conn.execute("SELECT session_id FROM target_static_reports WHERE session_id=%s", (session,)).fetchone() is None
    if phase == "interrupted":
        assert row["closed_at"] is None and row["close_reason"] is None
        try:
            sessions.recover_expired(intent, cleanup_verified=False, expected_manifest_sha256=digest)
        except SessionDenied:
            pass
        else:
            raise AssertionError("Recovery without host acknowledgement allowed")
        print("Interrupted ledger remains open; verified cleanup required")
    elif phase == "recovered":
        assert row["closed_at"] is not None and row["close_reason"] == "failed"
        assert not sessions.still_valid(intent, 1, "https://example.com/", "GET")
        for action in (lambda: sessions.open_fresh_session(intent),
                       lambda: sessions.reserve(intent, "https://example.com/catalog", "GET"),
                       lambda: sessions.close(intent, "completed")):
            try:
                action()
            except SessionDenied:
                pass
            else:
                raise AssertionError("Recovered session operation allowed")
        try:
            sessions.recover_expired(intent, cleanup_verified=True, expected_manifest_sha256="0"*64)
        except SessionDenied:
            pass
        else:
            raise AssertionError("Mismatched recovery digest allowed")
        assert sessions.recover_expired(intent, cleanup_verified=True, expected_manifest_sha256=digest) == row
        print("Expired interrupted session recovered exactly once; no relaunch or new reads")
    else:
        raise AssertionError("Unexpected recovery phase")


if __name__ == "__main__":
    main()
