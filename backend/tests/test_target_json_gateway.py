"""Controlled JSON connector: real TLS over loopback and private IPC.

The reviewed logical address is mapped to loopback ONLY inside the test child.
No public routing, database claim or independent firewall is exercised here.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from email.message import Message
import json
import multiprocessing
import socket
import ssl
import subprocess
import time
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest

from qaforge import target_transport as transport
from qaforge.api_json_job import preset_bytes
from qaforge.api_json_saved import canonical_contract
from qaforge.target_authorization import ReadPolicy
from qaforge.target_bridge import Document
from qaforge.target_connector import Connector, ConnectorDenied, ConnectorPlan, JsonDocument, request_pinned
from qaforge.target_egress import EgressBinding, EgressDenied
from qaforge.target_gateway import AdmissionDenied, PinnedRequest
from qaforge.target_json_gateway import JsonProbePlan, observe_json
from qaforge.target_scope import ProposedReadScope
from qaforge.target_session import SessionIntent

PATH = "/api/inventory"


def plan_with_minimum(minimum=7):
    spec = json.loads(preset_bytes())
    spec["paths"] = {PATH: spec["paths"][PATH]}
    rule = spec["paths"][PATH]["get"]["responses"]["200"]["content"]["application/json"]["schema"]["properties"]["stock"]
    rule["minimum"] = minimum
    raw, _, _ = canonical_contract(json.dumps(spec).encode())
    policy = ReadPolicy(UUID(int=1), UUID(int=2), ProposedReadScope("https://example.com", (PATH,)), 1)
    binding = EgressBinding(UUID(int=3), policy, ("1.1.1.1",))
    intent = SessionIntent(UUID(int=4), policy.project_id, policy.environment_id, binding.target_id, policy.digest, 1, 10)
    return JsonProbePlan(intent, binding, raw)


PLAN = plan_with_minimum()


def lookup(*args):
    assert args[0] == "example.com."
    return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("1.1.1.1", 443))]


def observe(socket_path, **kwargs):
    return observe_json(PLAN, PATH, expected_plan_sha256=PLAN.digest, socket_path=str(socket_path),
                        deadline=time.monotonic()+3, **kwargs)


def test_separate_plan_digests():
    original = PLAN.connector_plan
    html = replace(original, json_binding_sha256=None)
    assert original.digest != html.digest
    assert original.digest != plan_with_minimum(8).connector_plan.digest
    assert original.digest != replace(PLAN, intent=replace(PLAN.intent, seconds=9)).connector_plan.digest


@pytest.mark.parametrize("kind", ["scope","budget","target","project","address","origin","canonical"])
def test_invalid_plan(kind):
    i,b,raw=PLAN.intent,PLAN.binding,PLAN.contract
    if kind == "scope":
        b=replace(b,policy=replace(b.policy,scope=ProposedReadScope(b.policy.scope.origin,("/outside",))))
        i=replace(i,policy_sha256=b.policy.digest)
    elif kind == "budget":
        i=replace(i,max_requests=2)
    elif kind == "target":
        i=replace(i,target_id=UUID(int=99))
    elif kind == "project":
        i=replace(i,project_id=UUID(int=99))
    elif kind == "address":
        b=replace(b,addresses=("8.8.8.8",))
    elif kind == "origin":
        b=replace(b,policy=replace(b.policy,scope=ProposedReadScope("https://other.example.com",(PATH,))))
        i=replace(i,policy_sha256=b.policy.digest)
    else:
        raw += b" "
    with pytest.raises(ValueError):
        JsonProbePlan(i,b,raw)


@pytest.mark.parametrize("status,body", [(302,b"{}"),(199,b"{}"),(600,b"{}"),(True,b"{}"),(200,b"x"*16385)])
def test_json_document_rejects(status,body):
    with pytest.raises(ConnectorDenied):
        JsonDocument(status,body)


@pytest.mark.parametrize("status,types,length,extra", [
    (200,["text/html; charset=utf-8"],"2",[]),
    (200,[],"2",[]),
    (200,["application/json","application/json"],"2",[]),
    (200,["application/json"],"16385",[]),
    (200,["application/json"],"2",[("Transfer-Encoding","chunked")]),
    (200,["application/json"],"2",[("Content-Encoding","gzip")]),
    (302,["application/json"],"2",[("Location","https://example.com/other")]),
])
def test_response_profile_denied_before_body(monkeypatch,status,types,length,extra):
    response=Mock(status=status,headers=Message())
    for key,value in [("Content-Type",v) for v in types]+[("Content-Length",length)]+extra:
        response.headers[key]=value
    connection=Mock()
    connection.getresponse.return_value=response
    monkeypatch.setattr(transport,"_PinnedHTTPSConnection",lambda _:connection)
    with pytest.raises(transport.TransportDenied):
        transport._read_pinned(PinnedRequest("example.com","1.1.1.1",PATH),require_json=True)
    response.read.assert_not_called()
    connection.close.assert_called_once()


def test_plan_mismatch_and_outside_scope_never_reserve(tmp_path):
    for path,digest in [(PATH,"a"*64),("/outside",PLAN.digest)]:
        with pytest.raises(EgressDenied):
            observe_json(PLAN,path,expected_plan_sha256=digest,socket_path=str(tmp_path/"absent"),
                         deadline=time.monotonic()+3,reserve=lambda *a:pytest.fail("unexpected reserve"),
                         still_valid=lambda *a:pytest.fail("unexpected check"))


def test_revocation_before_transport(monkeypatch,tmp_path):
    monkeypatch.setattr(socket,"getaddrinfo",lookup)
    with pytest.raises(AdmissionDenied):
        observe(tmp_path/"absent",reserve=lambda *a:1,still_valid=lambda *a:False)


@pytest.mark.parametrize("release", [True,False])
def test_private_connector_profile_and_release(monkeypatch,tmp_path,release):
    monkeypatch.setattr(socket,"getaddrinfo",lookup)
    events=[]
    def reserve(*args):
        assert args==(PLAN.intent,"https://example.com"+PATH,"GET")
        events.append("reserve")
        return 1
    checks=iter((True,release))
    def valid(*args):
        events.append("check")
        return next(checks)
    def fetch(*args):
        assert args==("example.com","1.1.1.1",PATH)
        events.append("fetch")
        return JsonDocument(200,b'{"stock":7}')
    path=str(tmp_path/"connector.sock")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
        listener.bind(path)
        listener.listen(1)
        listener.settimeout(4)
        connector=Connector(PLAN.connector_plan,deadline=time.monotonic()+8,fetch=fetch)
        def serve():
            for _ in range(3):
                peer,_=listener.accept()
                with peer:
                    connector.serve(peer)
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker=pool.submit(serve)
            # An HTML frame must be refused without consuming the JSON ordinal.
            html=replace(PLAN.connector_plan,json_binding_sha256=None)
            with pytest.raises(ConnectorDenied):
                request_pinned(path,html,1,"1.1.1.1",PATH,deadline=time.monotonic()+3)
            if release:
                result=observe(path,reserve=reserve,still_valid=valid)
                assert result["outcome"]=="matched" and result["observed_status"]==200
                assert "stock" not in json.dumps(result)
            else:
                with pytest.raises(AdmissionDenied):
                    observe(path,reserve=reserve,still_valid=valid)
            with pytest.raises(ConnectorDenied):
                request_pinned(path,PLAN.connector_plan,1,"1.1.1.1",PATH,deadline=time.monotonic()+3)
            worker.result(timeout=5)
    assert events==["reserve","check","fetch","check"]


def test_wrong_document_type_refused(tmp_path):
    path=str(tmp_path/"connector.sock")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
        listener.bind(path)
        listener.listen(1)
        listener.settimeout(4)
        connector=Connector(PLAN.connector_plan,deadline=time.monotonic()+5,fetch=lambda *a:Document(200,b"{}"))
        def serve():
            peer,_=listener.accept()
            with peer:
                connector.serve(peer)
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker=pool.submit(serve)
            with pytest.raises(ConnectorDenied):
                request_pinned(path,PLAN.connector_plan,1,"1.1.1.1",PATH,deadline=time.monotonic()+3)
            worker.result(timeout=5)


def _tls_process(ipc,cert,key,ready,body,status):
    server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert,key)
    client=ssl.create_default_context(cafile=cert)
    assert client.check_hostname and client.verify_mode==ssl.CERT_REQUIRED
    sni,dials=[],[]
    server.set_servername_callback(lambda sock,name,ctx:sni.append(name))
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as upstream, socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
        upstream.bind(("127.0.0.1",0))
        upstream.listen(1)
        upstream.settimeout(5)
        local=upstream.getsockname()
        class FixtureSocket(socket.socket):
            def connect(self,address):
                assert address==("1.1.1.1",443)
                dials.append(address)
                return super().connect(local)
        def no_dns(*a,**k):
            raise AssertionError("Connector attempted name resolution")
        def serve_tls():
            raw,_=upstream.accept()
            with raw:
                raw.settimeout(5)
                with server.wrap_socket(raw,server_side=True) as tls:
                    request=bytearray()
                    while b"\r\n\r\n" not in request and len(request)<8192:
                        part=tls.recv(1024)
                        if not part:
                            break
                        request.extend(part)
                    assert request.startswith(b"GET /api/inventory HTTP/1.1\r\n")
                    assert b"Host: example.com\r\n" in request and b"Accept: application/json\r\n" in request
                    assert b"Cookie:" not in request and b"Authorization:" not in request
                    tls.sendall(f"HTTP/1.1 {status} Fixture\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\nSet-Cookie: private-canary\r\n\r\n".encode("ascii")+body)
        transport.socket=SimpleNamespace(socket=FixtureSocket,AF_INET=socket.AF_INET,SOCK_STREAM=socket.SOCK_STREAM)
        transport.ssl.create_default_context=lambda:client
        socket.getaddrinfo=no_dns
        with ThreadPoolExecutor(max_workers=1) as pool:
            task=pool.submit(serve_tls)
            connector=Connector(PLAN.connector_plan,deadline=time.monotonic()+10)
            listener.bind(ipc)
            listener.listen(1)
            listener.settimeout(5)
            ready.set()
            peer,_=listener.accept()
            with peer:
                connector.serve(peer)
            task.result(timeout=6)
    assert sni==["example.com"] and dials==[("1.1.1.1",443)]


@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    directory=tmp_path_factory.mktemp("json-tls")
    cert,key=directory/"cert.pem",directory/"key.pem"
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                    "-subj","/CN=example.com","-addext","subjectAltName=DNS:example.com",
                    "-keyout",str(key),"-out",str(cert)],check=True,capture_output=True,timeout=15)
    return str(cert),str(key)


@pytest.mark.parametrize("body,status,expected",[
    (b'{"stock":7}',200,"matched"),
    (b'{"stock":6}',200,"value_mismatch"),
    (b'{"stock":"7"}',200,"schema_mismatch"),
    (b'{"stock":7}',503,"undeclared_status"),
    (b'{invalid',200,"invalid_json"),
])
def test_real_tls_separate_process(monkeypatch,tmp_path,certificate,body,status,expected):
    path=tmp_path/"connector.sock"
    ctx=multiprocessing.get_context("spawn")
    ready=ctx.Event()
    child=ctx.Process(target=_tls_process,args=(str(path),*certificate,ready,body,status))
    monkeypatch.setattr(socket,"getaddrinfo",lookup)
    child.start()
    try:
        assert ready.wait(5)
        result=observe(path,reserve=lambda *a:1,still_valid=lambda *a:True)
        assert result["outcome"]==expected and result["observed_status"]==status
        assert "stock" not in json.dumps(result) and "private-canary" not in json.dumps(result)
        child.join(6)
        assert child.exitcode==0
    finally:
        if child.is_alive():
            child.kill()
        child.join()
        child.close()
