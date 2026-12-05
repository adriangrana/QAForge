from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from qaforge.target_authorization import ReadApproval, ReadPolicy
from qaforge.target_gateway import AdmissionDenied, PinnedRequest, ReadAdmission
from qaforge.target_scope import ProposedReadScope

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
ORIGIN = "https://example.com"
URL = ORIGIN + "/catalog"
POLICY = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope(ORIGIN, ("/catalog",)), 2)
APPROVAL = ReadApproval(UUID(int=3), POLICY, NOW, NOW + timedelta(hours=1))


def make(resolve, approval=APPROVAL, clock=lambda: NOW, revoked=lambda: False):
    return ReadAdmission(POLICY, approval, clock=clock, revoked=revoked, resolve=resolve)


def test_exact_destination_pin_and_attempt_cap():
    calls = []
    def resolve(host):
        calls.append(host)
        return ("8.8.8.8", "1.1.1.1")
    admission = make(resolve)
    assert admission.reserve(URL, "GET") == PinnedRequest("example.com", "1.1.1.1", "/catalog")
    assert admission.reserve(URL, "GET").address == "1.1.1.1"
    with pytest.raises(AdmissionDenied):
        admission.reserve(URL, "GET")
    assert calls == ["example.com", "example.com"]
    assert admission.attempts == 2


@pytest.mark.parametrize("url,method,approval", [
    (URL, "GET", None), (URL, "POST", APPROVAL), (ORIGIN + "/admin", "GET", APPROVAL),
    (URL + "?secret=x", "GET", APPROVAL), ("https://other.example.com/catalog", "GET", APPROVAL),
])
def test_denial_precedes_resolution(url, method, approval):
    calls = []
    admission = make(lambda host: calls.append(host), approval)
    with pytest.raises(AdmissionDenied, match="Request not authorized"):
        admission.reserve(url, method)
    assert calls == [] and admission.attempts == 0


@pytest.mark.parametrize("answers", [(), ("127.0.0.1",), ("8.8.8.8", "10.0.0.1"), ("::1",)])
def test_invalid_dns_consumes_attempt(answers):
    admission = make(lambda _: answers)
    with pytest.raises(AdmissionDenied, match="Destination resolution rejected"):
        admission.reserve(URL, "GET")
    assert admission.attempts == 1


def test_resolver_error_is_sanitized():
    def resolve(_):
        raise OSError("private-canary")
    admission = make(resolve)
    with pytest.raises(AdmissionDenied, match="^Destination resolution rejected$") as error:
        admission.reserve(URL, "GET")
    assert error.value.__suppress_context__
    assert admission.attempts == 1


@pytest.mark.parametrize("expired", [False, True])
def test_recheck_after_resolution(expired):
    state = {"revoked": False, "now": NOW}
    def resolve(_):
        if expired:
            state["now"] = APPROVAL.expires_at
        else:
            state["revoked"] = True
        return ("8.8.8.8",)
    admission = make(resolve, clock=lambda: state["now"], revoked=lambda: state["revoked"])
    with pytest.raises(AdmissionDenied, match="Authorization no longer valid"):
        admission.reserve(URL, "GET")
    assert admission.attempts == 1


def test_failed_revocation_lookup_denies_before_dns():
    def unavailable():
        raise RuntimeError("private-canary")
    calls = []
    admission = make(lambda host: calls.append(host), revoked=unavailable)
    with pytest.raises(AdmissionDenied, match="Request not authorized"):
        admission.reserve(URL, "GET")
    assert calls == [] and admission.attempts == 0


def test_concurrent_reservations_cannot_overspend():
    admission = make(lambda _: ("8.8.8.8",))
    def attempt(_):
        try:
            admission.reserve(URL, "GET")
            return True
        except AdmissionDenied:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(20))) == 2
    assert admission.attempts == 2
