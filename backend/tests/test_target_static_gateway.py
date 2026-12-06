from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from qaforge import target_static_gateway as gateway
from qaforge.target_bridge import BridgeDenied, Document
from qaforge.target_deadline import Outcome
from qaforge.target_session import SessionDenied, SessionIntent
from qaforge.target_transport import ReadResponse

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
INTENT = SessionIntent(*(UUID(int=i) for i in range(1, 5)), "a"*64, 2, 10)
URL = "https://example.com/"
ROW = {**asdict(INTENT), "created_at": NOW, "deadline_at": NOW + timedelta(seconds=10),
       "requests_used": 0, "closed_at": None, "close_reason": None}


def callbacks(response):
    return dict(reserve=lambda *_: 1, still_valid=lambda *_: True,
                resolve=lambda _: ("1.1.1.1",), transport=lambda _: response)


@pytest.mark.parametrize("status", [200, 404, 500])
def test_static_document(status):
    assert gateway.read_static(INTENT, URL, **callbacks(ReadResponse(status, b"<h1>fixture</h1>"))) == Document(status, b"<h1>fixture</h1>")


@pytest.mark.parametrize("response", [ReadResponse(201, b"ok"), ReadResponse(401, b"ok"),
                                      ReadResponse(200, b"\xff")])
def test_unsupported_document(response):
    with pytest.raises(BridgeDenied):
        gateway.read_static(INTENT, URL, **callbacks(response))


def test_default_transport_requires_html(monkeypatch):
    observed = []
    def transport(request, *, require_html):
        observed.append(require_html)
        return ReadResponse(200, b"ok")
    monkeypatch.setattr(gateway, "_read_pinned", transport)
    assert gateway._html_transport(None) == ReadResponse(200, b"ok")
    assert observed == [True]


def noop():
    pass


@pytest.mark.parametrize("outcome,reason", [(Outcome.COMPLETED,"completed"), (Outcome.FAILED,"failed"), (Outcome.DEADLINE,"failed")])
def test_supervisor_closes_after_worker(monkeypatch, outcome, reason):
    events = []
    def launch(operation, args, *, seconds):
        assert 0 < seconds <= INTENT.seconds
        assert operation is noop and args == ()
        events.append("launch")
        return outcome
    monkeypatch.setattr(gateway,"run_bounded",launch)
    assert gateway.supervise_session(INTENT, noop, open_fresh=lambda _: ROW,
                                     close=lambda i,r:events.append((i,r))) == outcome
    assert events == ["launch",(INTENT,reason)]


@pytest.mark.parametrize("patch", [{"requests_used":1},{"closed_at":NOW},{"close_reason":"failed"},
                                  {"max_requests":3},{"deadline_at":NOW+timedelta(seconds=11)}])
def test_bad_fresh_row_never_launches(monkeypatch, patch):
    events = []
    monkeypatch.setattr(gateway,"run_bounded",lambda *a,**k:pytest.fail("unexpected launch"))
    with pytest.raises(SessionDenied):
        gateway.supervise_session(INTENT, noop, open_fresh=lambda _: {**ROW,**patch},
                                  close=lambda i,r:events.append((i,r)))
    assert events == [(INTENT,"failed")]


def test_duplicate_open_never_launches_or_closes(monkeypatch):
    monkeypatch.setattr(gateway,"run_bounded",lambda *a,**k:pytest.fail("unexpected launch"))
    def denied(_):
        raise SessionDenied("already opened")
    with pytest.raises(SessionDenied):
        gateway.supervise_session(INTENT, noop, open_fresh=denied, close=lambda *a:pytest.fail("unexpected close"))


def test_launch_failure_still_closes(monkeypatch):
    events = []
    def fail(*a,**k):
        raise RuntimeError("failed launch")
    monkeypatch.setattr(gateway,"run_bounded",fail)
    with pytest.raises(RuntimeError):
        gateway.supervise_session(INTENT, noop, open_fresh=lambda _: ROW,close=lambda i,r:events.append(r))
    assert events == ["failed"]


def test_close_failure_not_success(monkeypatch):
    monkeypatch.setattr(gateway,"run_bounded",lambda *a,**k:Outcome.COMPLETED)
    def fail(*a):
        raise RuntimeError("failed close")
    with pytest.raises(RuntimeError):
        gateway.supervise_session(INTENT, noop, open_fresh=lambda _: ROW,close=fail)


def test_expired_before_spawn(monkeypatch):
    ticks=iter([10.0,20.0])
    monkeypatch.setattr(gateway.time,"monotonic",lambda:next(ticks))
    monkeypatch.setattr(gateway,"run_bounded",lambda *a,**k:pytest.fail("unexpected launch"))
    events=[]
    assert gateway.supervise_session(INTENT,noop,open_fresh=lambda _:ROW,close=lambda i,r:events.append(r)) == Outcome.DEADLINE
    assert events == ["failed"]



@pytest.mark.parametrize("reason", ["completed", "cancelled", "failed"])
def test_supervisor_uses_trusted_terminal_decision(monkeypatch, reason):
    monkeypatch.setattr(gateway, "run_bounded", lambda *a, **k: Outcome.COMPLETED)
    closed = []
    result = gateway.supervise_session(INTENT, noop, open_fresh=lambda _: ROW,
                                       close=lambda i, r: closed.append(r),
                                       terminal_reason=lambda: reason)
    assert result is Outcome(reason) and closed == [reason]


def test_supervisor_missing_decision_fails_closed(monkeypatch):
    monkeypatch.setattr(gateway, "run_bounded", lambda *a, **k: Outcome.COMPLETED)
    closed = []
    with pytest.raises(SessionDenied):
        gateway.supervise_session(INTENT, noop, open_fresh=lambda _: ROW,
                                  close=lambda i, r: closed.append(r), terminal_reason=lambda: None)
    assert closed == ["failed"]


def test_terminal_decision_cannot_override_timeout(monkeypatch):
    monkeypatch.setattr(gateway, "run_bounded", lambda *a, **k: Outcome.DEADLINE)
    closed = []
    assert gateway.supervise_session(INTENT, noop, open_fresh=lambda _: ROW,
                                     close=lambda i, r: closed.append(r),
                                     terminal_reason=lambda: pytest.fail("unexpected decision read")) is Outcome.DEADLINE
    assert closed == ["failed"]
