"""Local real TLS + Unix socket composition; only the ledger is synthetic."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import multiprocessing
import subprocess
import time
from uuid import UUID

import pytest
from qaforge.target_bridge import BridgeDenied, Document, request_document
from qaforge.target_deadline import Outcome
from qaforge.target_session import SessionDenied, SessionIntent
from qaforge.target_static_gateway import supervise_session
from target_pipeline_broker import CATALOG, HOME, ORIGIN, SCOPE, serve_fixture

INTENT = SessionIntent(*(UUID(int=i) for i in range(1, 5)), "a"*64, 2, 10)


def test_local_verified_tls_document_pipeline(tmp_path):
    cert, key = tmp_path/"cert.pem", tmp_path/"key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=example.com", "-addext", "subjectAltName=DNS:example.com",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True, timeout=15)
    ipc = tmp_path/"ipc.sock"
    used = []
    def reserve(intent, url, method):
        assert intent == INTENT
        if len(used) >= intent.max_requests or not SCOPE.matches(url, method):
            raise SessionDenied("Denied")
        used.append(url)
        return len(used)
    def still_valid(intent, ordinal, url, method):
        return intent == INTENT and ordinal <= len(used) and used[ordinal-1] == url and method == "GET"
    def request(url):
        return request_document(str(ipc), url, deadline=time.monotonic()+5)
    with ThreadPoolExecutor(max_workers=1) as pool:
        server = pool.submit(serve_fixture, INTENT, ipc, cert, key, reserve, still_valid)
        deadline = time.monotonic()+4
        while not ipc.exists() and time.monotonic() < deadline:
            if server.done():
                server.result()
            time.sleep(0.01)
        assert ipc.exists()
        with pytest.raises(BridgeDenied):
            request(ORIGIN+"/outside")
        assert request(ORIGIN+"/") == Document(200, HOME)
        assert request(ORIGIN+"/catalog") == Document(404, CATALOG)
        with pytest.raises(BridgeDenied):
            request(ORIGIN+"/")
        server.result(timeout=5)
    assert used == [ORIGIN+"/", ORIGIN+"/catalog"]


def _blocked_child():
    time.sleep(20)


def test_real_supervised_session_deadline():
    intent = SessionIntent(*(UUID(int=i) for i in range(1, 5)), "a"*64, 2, 1)
    now = datetime.now(timezone.utc)
    row = {**asdict(intent), "created_at": now, "deadline_at": now+timedelta(seconds=1),
           "requests_used": 0, "closed_at": None, "close_reason": None}
    closed=[]
    before={p.pid for p in multiprocessing.active_children()}
    assert supervise_session(intent, _blocked_child, open_fresh=lambda _:row,
                             close=lambda i,r:closed.append((i,r))) is Outcome.DEADLINE
    assert closed == [(intent,"failed")]
    assert {p.pid for p in multiprocessing.active_children()} == before
