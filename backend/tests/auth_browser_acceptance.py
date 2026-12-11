"""Native sandboxed Chromium authentication and reset acceptance."""
from qaforge.auth_runner import run_auth_fixture


def test_real_authenticated_fixture():
    assert run_auth_fixture() == {
        "schema": "qaforge-auth-fixture-v1", "identity": "synthetic-viewer",
        "status": "completed", "requests": 10, "unauthenticated_denied": True,
        "authenticated_read": True, "controlled_mutation": True,
        "stale_session_denied": True, "seed_restored": True, "external_execution": False}
