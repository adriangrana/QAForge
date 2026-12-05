"""Real local IPC controls, no external traffic."""
from concurrent.futures import ThreadPoolExecutor
import multiprocessing
import socket
import struct
import time

import pytest
from qaforge.target_bridge import BridgeDenied, Document, MAX_HTML, request_document, serve_connection
from qaforge.target_scope import ProposedReadScope

SCOPE = ProposedReadScope("https://example.com", ("/",))


@pytest.mark.parametrize("status,body", [(302,b""),(200,b"\xff"),(200,b"x"*(MAX_HTML+1)),(True,b""),(200,"x")])
def test_invalid_document(status,body):
    with pytest.raises(BridgeDenied):
        Document(status,body)


@pytest.mark.parametrize("frame", [b"",struct.pack("!I",0),struct.pack("!I",1025),
    struct.pack("!I",3)+b"a",struct.pack("!I",1)+b"\xff",
    struct.pack("!I",len(b"https://example.com/"))+b"https://example.com/"+b"x",
    struct.pack("!I",len(b"https://example.com/admin"))+b"https://example.com/admin",
    struct.pack("!I",len(b"https://other.example.com/"))+b"https://other.example.com/"])
def test_malformed_request_never_fetches(frame):
    calls=[]
    left,right=socket.socketpair()
    with left,right,ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(serve_connection,right,lambda url:calls.append(url),scope=SCOPE,deadline=time.monotonic()+2)
        left.sendall(frame)
        left.shutdown(socket.SHUT_WR)
        assert left.recv(6)==struct.pack("!HI",0,0)
        future.result(timeout=3)
    assert not calls


def test_round_trip(tmp_path):
    path=str(tmp_path/"bridge.sock")
    calls=[]
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(path)
        server.listen(1)
        def run():
            conn,_=server.accept()
            with conn:
                def fetch(url):
                    calls.append(url)
                    return Document(404,b"<p>fixture</p>")
                serve_connection(conn,fetch,scope=SCOPE,deadline=time.monotonic()+2)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(run)
            assert request_document(path,"https://example.com/",deadline=time.monotonic()+2)==Document(404,b"<p>fixture</p>")
            future.result(timeout=3)
    assert calls==["https://example.com/"]


def test_missing_broker(tmp_path):
    with pytest.raises(BridgeDenied,match="Bridge unavailable"):
        request_document(str(tmp_path/"missing"),"https://example.com/",deadline=time.monotonic()+2)


@pytest.mark.parametrize("url", ["http://example.com/", "https://example.com/\n", "https://example.com/"+ "x"*1024, None])
def test_invalid_client_url(url):
    with pytest.raises(BridgeDenied,match="Invalid bridge request"):
        request_document("/unused",url,deadline=time.monotonic()+2)


def _broker_process(path, ready):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(path)
        server.listen(1)
        server.settimeout(4)
        ready.set()
        for _ in range(2):
            conn,_=server.accept()
            with conn:
                serve_connection(conn,lambda _:Document(200,b"<h1>fixture</h1>"),
                                 scope=SCOPE,deadline=time.monotonic()+2)


def test_separate_broker_process(tmp_path):
    path=str(tmp_path/"ipc.sock")
    ctx=multiprocessing.get_context("spawn")
    ready=ctx.Event()
    child=ctx.Process(target=_broker_process,args=(path,ready),daemon=True)
    child.start()
    try:
        assert ready.wait(4)
        with pytest.raises(BridgeDenied):
            request_document(path,"https://example.com/admin",deadline=time.monotonic()+2)
        assert request_document(path,"https://example.com/",deadline=time.monotonic()+2)==Document(200,b"<h1>fixture</h1>")
        child.join(4)
        assert child.exitcode==0
    finally:
        if child.is_alive():
            child.kill()
        child.join()
        child.close()
