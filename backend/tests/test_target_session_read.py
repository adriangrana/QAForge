from uuid import UUID

import pytest
from qaforge.target_gateway import AdmissionDenied, PinnedRequest
from qaforge.target_session import SessionIntent
from qaforge.target_session_read import read_durable
from qaforge.target_transport import ReadResponse, MAX_BODY_BYTES

ORIGIN = "https://example.com"
URL = ORIGIN + "/catalog"
INTENT = SessionIntent(*(UUID(int=i) for i in range(1, 5)), "a"*64, 2, 10)


def callbacks(events, *, answers=("8.8.8.8", "1.1.1.1"), checks=(True, True),
              response=ReadResponse(200, b"fixture"), ordinal=1):
    validity = iter(checks)
    def reserve(intent, url, method):
        events.append(("reserve", intent, url, method))
        if isinstance(ordinal, Exception):
            raise ordinal
        return ordinal
    def resolve(host):
        events.append(("resolve", host))
        if isinstance(answers, Exception):
            raise answers
        return answers
    def still_valid(intent, ordinal, url, method):
        events.append(("check", ordinal))
        return next(validity)
    def transport(request):
        events.append(("transport", request))
        if isinstance(response, Exception):
            raise response
        return response
    return dict(reserve=reserve, resolve=resolve, still_valid=still_valid, transport=transport)


def test_exact_pipeline_and_last_slot():
    events = []
    assert read_durable(INTENT, URL, **callbacks(events, ordinal=2)) == ReadResponse(200, b"fixture")
    assert events == [("reserve", INTENT, URL, "GET"), ("resolve", "example.com"),
                      ("check", 2), ("transport", PinnedRequest("example.com", "1.1.1.1", "/catalog")), ("check", 2)]


@pytest.mark.parametrize("url", ["http://example.com/catalog", URL+"?x=1", URL+"#x",
    "https://example.com:443/catalog", "https://example.com/../catalog", URL+"\n"])
def test_invalid_url_never_reserves(url):
    events = []
    with pytest.raises(AdmissionDenied, match="Durable request denied"):
        read_durable(INTENT, url, **callbacks(events))
    assert events == []


@pytest.mark.parametrize("ordinal", [ValueError("private-canary"), True, 0, 3])
def test_ledger_denial_precedes_dns(ordinal):
    events = []
    with pytest.raises(AdmissionDenied, match="^Durable request denied$"):
        read_durable(INTENT, URL, **callbacks(events, ordinal=ordinal))
    assert [event[0] for event in events] == ["reserve"]


@pytest.mark.parametrize("answers", [(), ("127.0.0.1",), ("8.8.8.8", "10.0.0.1"), OSError("private-canary")])
def test_bad_resolution_consumes_slot_without_dial(answers):
    events = []
    with pytest.raises(AdmissionDenied, match="^Durable read rejected$"):
        read_durable(INTENT, URL, **callbacks(events, answers=answers))
    assert [event[0] for event in events] == ["reserve", "resolve"]


@pytest.mark.parametrize("checks,sequence", [((False,), ["reserve", "resolve", "check"]),
    ((True, False), ["reserve", "resolve", "check", "transport", "check"])])
def test_revocation_or_deadline_discards_attempt(checks, sequence):
    events = []
    with pytest.raises(AdmissionDenied):
        read_durable(INTENT, URL, **callbacks(events, checks=checks))
    assert [event[0] for event in events] == sequence


@pytest.mark.parametrize("response", [ReadResponse(302,b""), ReadResponse(200,b"x"*(MAX_BODY_BYTES+1)),
    ReadResponse(True,b""), ReadResponse(200,"private-canary"), OSError("private-canary")])
def test_invalid_transport_never_retries(response):
    events = []
    with pytest.raises(AdmissionDenied, match="^Durable read rejected$"):
        read_durable(INTENT, URL, **callbacks(events, response=response))
    assert [event[0] for event in events] == ["reserve", "resolve", "check", "transport"]
