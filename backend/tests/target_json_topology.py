"""Disposable JSON split topology only. No public target or launcher.

The test maps a reviewed logical address to the dedicated private fixture
network at the connector socket boundary. The broker owns DB access and only
returns a minimized assertion report, never a body or header.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

from qaforge.api_json_job import preset_bytes
from qaforge.api_json_saved import canonical_contract
from qaforge.target_json_launch import decode_json_plan, observe_contract
from qaforge.target_launch import MAX_PLAN_BYTES
from qaforge.target_session import SessionIntent
from qaforge.target_deadline import Outcome, run_bounded
from qaforge.target_lifecycle import TERMINAL_PATH, publish_terminal, serve_private_socket
from qaforge.target_connector import Connector
from qaforge.target_static_gateway import supervise_session

PLAN_PATH=Path("/plan/launch.json")
REPORT_PATH=Path("/tmp/json-observations.json")
IPC="/connector/transport.sock"
ORIGIN="https://example.com"
PATHS=("/api/health","/api/inventory")
LOGICAL="1.1.1.1"


def denied(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Unexpected JSON launch admission")


def contract():
    spec=json.loads(preset_bytes())
    spec["paths"]={p:spec["paths"][p] for p in PATHS}
    rule=spec["paths"][PATHS[1]]["get"]["responses"]["200"]["content"]["application/json"]["schema"]["properties"]["stock"]
    rule["minimum"]=8
    return canonical_contract(json.dumps(spec).encode())[0]


def load(digest):
    with PLAN_PATH.open("rb") as stream:
        plan=decode_json_plan(stream.read(MAX_PLAN_BYTES+1),digest)
    assert plan.paths==PATHS and plan.probe.contract==contract()
    assert plan.intent.max_requests==2 and plan.intent.seconds in (20,35)
    return plan


def prepare(project, recovery=False):
    from qaforge import m2_targets as targets, m1_store as store, m2_target_sessions as sessions
    from qaforge import m2_target_json_launch as launch
    from qaforge.project_policy import DEFAULT_PROJECT
    assert project!=DEFAULT_PROJECT and os.environ["QAFORGE_DB_NAME"]=="qaforge"
    def fresh():
        target=targets.create(project,project,uuid4(),ORIGIN,list(PATHS),2,1)
        targets.change(project,project,target["id"],target["policy_sha256"],approve=True)
        intent=SessionIntent(uuid4(),project,project,target["id"],target["policy_sha256"],2,20 if recovery else 35)
        return launch.prepare_manifest(intent,addresses=(LOGICAL,),contract=contract(),confirmed=True)

    revoked=fresh()
    targets.change(project,project,revoked.intent.target_id,revoked.intent.policy_sha256,approve=False)
    denied(lambda:launch.check_manifest(revoked.encode(),revoked.digest))
    denied(lambda:launch.claim_manifest(revoked.encode(),revoked.digest))

    concurrent=fresh()
    stale=replace(concurrent,prepared_at=concurrent.prepared_at-timedelta(minutes=6),
                  valid_until=concurrent.valid_until-timedelta(minutes=6))
    denied(lambda:launch.claim_manifest(stale.encode(),stale.digest))
    denied(lambda:sessions.open_fresh_launch(concurrent))
    def claim(_):
        try:
            return launch.claim_manifest(concurrent.encode(),concurrent.digest)[1]
        except ValueError:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=[row for row in pool.map(claim,range(2)) if row is not None]
    assert len(rows)==1 and rows[0]["launch_manifest_sha256"]==concurrent.digest and rows[0]["requests_used"]==0
    assert sessions.reserve_json(concurrent,ORIGIN+PATHS[0],"GET")==1
    assert sessions.still_valid_json(concurrent,1,ORIGIN+PATHS[0],"GET")
    targets.change(project,project,concurrent.intent.target_id,concurrent.intent.policy_sha256,approve=False)
    assert not sessions.still_valid_json(concurrent,1,ORIGIN+PATHS[0],"GET")
    denied(lambda:sessions.reserve_json(concurrent,ORIGIN+PATHS[1],"GET"))
    sessions.close(concurrent.intent,"cancelled")

    plan=fresh()
    intent=plan.intent
    assert launch.check_manifest(plan.encode(),plan.digest)==plan
    denied(lambda:launch.check_manifest(plan.encode(),"0"*64))
    denied(lambda:launch.prepare_manifest(intent,addresses=(LOGICAL,),contract=contract(),confirmed=False))
    with store.connect() as conn:
        assert conn.execute("SELECT id FROM target_read_sessions WHERE target_id=%s",(intent.target_id,)).fetchone() is None
    print(plan.encode().decode("ascii"))
    print(plan.digest)


def stage(digest):
    from qaforge.target_runtime import require_isolated_browser
    require_isolated_browser()
    raw=sys.stdin.buffer.read(MAX_PLAN_BYTES+3)
    if raw.endswith(b"\r\n"):
        raw=raw[:-2]
    elif raw.endswith(b"\n"):
        raw=raw[:-1]
    plan=decode_json_plan(raw,digest)
    assert plan.paths==PATHS and plan.probe.contract==contract()
    fd=os.open(PLAN_PATH,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o400)
    with os.fdopen(fd,"wb") as stream:
        stream.write(plan.encode())
    print("JSON manifest staged write-once")


def no_credentials():
    assert not any(n.startswith("QAFORGE_DB_") for n in os.environ)
    assert "QAFORGE_API_TOKEN" not in os.environ


def upstream():
    from target_firewall_control import assert_unprivileged
    assert_unprivileged()
    no_credentials()
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("/cert/cert.pem","/cert/key.pem")
    names=[]
    context.set_servername_callback(lambda sock,name,ctx:names.append(name))
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind(("0.0.0.0",443))
        listener.listen(2)
        listener.settimeout(80)
        print("JSON TLS upstream ready",flush=True)
        for path,body in zip(PATHS,(b'{"ready":true}',b'{"stock":7}')):
            raw,_=listener.accept()
            with raw:
                raw.settimeout(5)
                with context.wrap_socket(raw,server_side=True) as tls:
                    req=bytearray()
                    while b"\r\n\r\n" not in req and len(req)<8192:
                        part=tls.recv(1024)
                        if not part:
                            break
                        req.extend(part)
                    assert req.startswith(f"GET {path} HTTP/1.1\r\n".encode("ascii"))
                    assert b"Host: example.com\r\n" in req and b"Accept: application/json\r\n" in req
                    assert b"Cookie:" not in req and b"Authorization:" not in req
                    tls.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "+
                                str(len(body)).encode("ascii")+b"\r\nConnection: close\r\nSet-Cookie: private-canary\r\n\r\n"+body)
                    print("JSON upstream completed one approved TLS read",flush=True)
    assert names==["example.com","example.com"]
    print("JSON upstream verified two exact GETs and TLS SNI",flush=True)


def connector_worker(plan,actual,canary):
    from target_firewall_control import assert_unprivileged,fixture_address,blocked,tcp
    from qaforge import target_transport as transport
    assert_unprivileged()
    no_credentials()
    assert fixture_address(actual)==actual and fixture_address(canary)==canary and actual!=canary
    assert not Path("/cert/key.pem").exists() and not Path("/ipc").exists()
    for _ in range(3):
        blocked(tcp,canary,443)
    context=ssl.create_default_context(cafile="/trust/cert.pem")
    assert context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED
    dials=[]
    class FixtureSocket(socket.socket):
        def connect(self,address):
            assert address==(LOGICAL,443)
            dials.append(address)
            return super().connect((actual,443))
    def no_dns(*a,**k):
        raise AssertionError("Connector attempted DNS")
    transport.socket=SimpleNamespace(socket=FixtureSocket,AF_INET=socket.AF_INET,SOCK_STREAM=socket.SOCK_STREAM)
    transport.ssl.create_default_context=lambda:context
    socket.getaddrinfo=no_dns
    deadline=time.monotonic()+45
    role=Connector(plan.connector_plan,deadline=deadline)
    assert serve_private_socket(IPC,role.serve,deadline=deadline,
                                ready=lambda:print("JSON connector ready",flush=True))=="completed"
    assert dials==[(LOGICAL,443)]*2
    print("JSON connector verified exactly two pinned TLS dials; kernel canary blocked",flush=True)


def broker_worker(plan, recovery=False):
    from qaforge import m2_target_sessions as sessions
    from qaforge import m2_target_json_launch as launch
    from qaforge import target_session_read
    assert {name for _,name in socket.if_nameindex()}=={"lo","eth0"}
    assert not Path("/cert").exists() and not Path("/trust").exists()
    def no_direct(*a,**k):
        raise AssertionError("Direct transport forbidden")
    target_session_read._read_pinned=no_direct
    # Denied attempts must not consume any admission or reach the connector.
    wrong=replace(plan,prepared_at=plan.prepared_at-timedelta(seconds=1),
                  valid_until=plan.valid_until-timedelta(seconds=1))
    denied(lambda:sessions.reserve_json(wrong,ORIGIN+PATHS[0],"GET"))
    denied(lambda:sessions.reserve_json(plan,ORIGIN+PATHS[1],"GET"))
    denied(lambda:sessions.reserve_json(plan,ORIGIN+PATHS[0],"POST"))
    denied(lambda:launch.claim_manifest(plan.encode(),plan.digest))
    def reserve(intent,url,method):
        assert intent==plan.intent
        ordinal=sessions.reserve_json(plan,url,method)
        denied(lambda:sessions.reserve_json(plan,url,method))
        assert not sessions.still_valid_json(wrong,ordinal,url,method)
        return ordinal
    def valid(intent,ordinal,url,method):
        assert intent==plan.intent
        return sessions.still_valid_json(plan,ordinal,url,method)
    if recovery:
        from qaforge.target_json_gateway import observe_json
        first=observe_json(plan.probe,PATHS[0],expected_plan_sha256=plan.probe.digest,
                           manifest_sha256=plan.digest,socket_path=IPC,deadline=time.monotonic()+10,
                           reserve=reserve,still_valid=valid)
        assert first["outcome"]=="matched"
        print("JSON recovery barrier after first admitted GET",flush=True)
        time.sleep(60)
        raise AssertionError("Recovery broker was not interrupted")
    report=observe_contract(plan,expected_sha256=plan.digest,socket_path=IPC,
                            deadline=time.monotonic()+30,reserve=reserve,still_valid=valid)
    assert report["counts"]=={"matched":1,"value_mismatch":1}
    with REPORT_PATH.open("xb") as stream:
        stream.write(json.dumps(report,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii"))


def broker(plan, recovery=False):
    from qaforge import m2_target_sessions as sessions
    from qaforge import m2_target_json_launch as launch
    def opener(intent):
        assert intent==plan.intent
        actual,row=launch.claim_manifest(plan.encode(),plan.digest)
        assert actual==plan
        return row
    result=supervise_session(plan.intent,broker_worker,(plan,recovery),open_fresh=opener,close=sessions.close)
    assert result is Outcome.COMPLETED,result
    row=sessions.open_session(plan.intent)
    assert row["requests_used"]==2 and row["close_reason"]=="completed" and row["launch_manifest_sha256"]==plan.digest
    print("JSON broker completed with two committed ordered reservations",flush=True)


def verify(digest):
    from qaforge import m2_target_sessions as sessions,m1_store as store
    from qaforge import m2_target_json_launch as launch
    from qaforge.target_launch import decode_plan
    from qaforge.m2_target_reports import import_controlled_report
    envelope=json.loads(sys.stdin.buffer.read(2*MAX_PLAN_BYTES+1))
    plan=decode_json_plan(envelope["plan"].encode("ascii"),digest)
    report=envelope["report"]
    assert plan.paths==PATHS and plan.probe.contract==contract()
    assert report=={"schema":"controlled-json-batch-v1","source_kind":"controlled_tls_fixture",
        "session_id":str(plan.intent.id),"launch_manifest_sha256":digest,
        "contract_sha256":sha256(plan.probe.contract).hexdigest(),
        "items":[{"schema":"controlled-json-observation-v1","source_kind":"controlled_tls_fixture",
                  "probe_sha256":plan.probe.digest,"contract_sha256":sha256(plan.probe.contract).hexdigest(),
                  "path":path,"method":"GET","observed_status":200,"outcome":outcome}
                 for path,outcome in zip(PATHS,("matched","value_mismatch"))],
        "counts":{"matched":1,"value_mismatch":1},"complete":True,"all_matched":False}
    row=sessions.open_session(plan.intent)
    assert row["requests_used"]==2 and row["close_reason"]=="completed" and row["closed_at"] is not None
    assert row["launch_manifest_sha256"]==digest
    denied(lambda:launch.claim_manifest(plan.encode(),digest))
    denied(lambda:sessions.reserve_json(plan,ORIGIN+PATHS[0],"GET"))
    assert not sessions.still_valid_json(plan,2,ORIGIN+PATHS[1],"GET")
    denied(lambda:decode_plan(plan.encode(),digest))
    denied(lambda:import_controlled_report(plan.intent,{},start_path=PATHS[0],max_pages=2))
    with store.connect() as conn:
        assert conn.execute("SELECT session_id FROM target_static_reports WHERE session_id=%s",(plan.intent.id,)).fetchone() is None
    print("Exact JSON manifest and minimized observations verified; closed session and static import denied")


def persist(digest):
    from copy import deepcopy
    from qaforge import m2_target_json_reports as reports, m2_target_sessions as sessions, m1_store as store
    envelope=json.loads(sys.stdin.buffer.read(2*MAX_PLAN_BYTES+1))
    plan=decode_json_plan(envelope["plan"].encode("ascii"),digest)
    report=envelope["report"]
    denied(lambda:reports.import_report(plan,report,cleanup_verified=False))
    wrong=replace(plan,prepared_at=plan.prepared_at-timedelta(seconds=1),
                  valid_until=plan.valid_until-timedelta(seconds=1))
    denied(lambda:reports.import_report(wrong,report,cleanup_verified=True))
    partial=deepcopy(report)
    partial["items"].pop()
    denied(lambda:reports.import_report(plan,partial,cleanup_verified=True))
    first=reports.import_report(plan,report,cleanup_verified=True)
    assert first==reports.import_report(plan,report,cleanup_verified=True)
    changed=deepcopy(report)
    changed["items"][1]["outcome"]="matched"
    changed["counts"]={"matched":2}
    changed["all_matched"]=True
    denied(lambda:reports.import_report(plan,changed,cleanup_verified=True))
    # No completed evidence for the cancelled concurrency control.
    with store.connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM target_json_reports").fetchone()["n"]==1
        stored=conn.execute(reports._QUERY+" WHERE s.id=%s",(plan.intent.id,)).fetchone()
        assert reports._checked(stored)["report_sha256"]==first["report_sha256"]
        for patch in ({"launch_manifest":stored["launch_manifest"]+" "},
                      {"report_sha256":"0"*64},{"report":changed},
                      {"close_reason":"cancelled"},{"requests_used":1},
                      {"project_id":uuid4()}):
            denied(lambda:reports._checked({**stored,**patch}))
    print("Controlled TLS JSON report persisted:",first["report_sha256"])


def recovery_control(digest, phase):
    from qaforge import m2_target_json_launch as launch, m2_target_sessions as sessions, m1_store as store
    from qaforge import m2_target_json_reports as reports
    raw=sys.stdin.buffer.read(MAX_PLAN_BYTES+3).rstrip(b"\r\n")
    plan=decode_json_plan(raw,digest)
    assert plan.intent.seconds==20
    with store.connect() as conn:
        _,_,row=sessions._lock(conn,plan.intent)
        assert row is not None and row["requests_used"]==1 and row["launch_manifest_sha256"]==digest
        assert conn.execute("SELECT session_id FROM target_json_reports WHERE session_id=%s",(plan.intent.id,)).fetchone() is None
        assert conn.execute("SELECT session_id FROM target_static_reports WHERE session_id=%s",(plan.intent.id,)).fetchone() is None
    denied(lambda:launch.claim_manifest(raw,digest))
    denied(lambda:launch.recover_manifest(raw,digest,cleanup_verified=False))
    wrong=replace(plan,prepared_at=plan.prepared_at-timedelta(seconds=1),
                  valid_until=plan.valid_until-timedelta(seconds=1))
    denied(lambda:launch.recover_manifest(wrong.encode(),wrong.digest,cleanup_verified=True))
    if phase=="before":
        assert row["closed_at"] is None
        denied(lambda:launch.recover_manifest(raw,digest,cleanup_verified=True))
    elif phase=="after":
        recovered=launch.recover_manifest(raw,digest,cleanup_verified=True)
        assert recovered["requests_used"]==1 and recovered["close_reason"]=="failed"
        assert recovered==launch.recover_manifest(raw,digest,cleanup_verified=True)
        assert not sessions.still_valid_json(plan,1,ORIGIN+PATHS[0],"GET")
        denied(lambda:sessions.reserve_json(plan,ORIGIN+PATHS[1],"GET"))
        denied(lambda:sessions.close(plan.intent,"completed"))
        denied(lambda:reports.import_report(plan,{},cleanup_verified=True))
    else:
        raise ValueError("Invalid recovery phase")
    print("JSON recovery control verified:",phase)


def main():
    args=sys.argv[1:]
    if args==["upstream"]:
        upstream()
    elif len(args)==2 and args[0] in ("prepare","prepare-recovery"):
        prepare(UUID(args[1]),recovery=args[0]=="prepare-recovery")
    elif len(args)==2 and args[0]=="stage":
        stage(args[1])
    elif len(args)==2 and args[0] in ("broker","broker-recovery"):
        broker(load(args[1]),recovery=args[0]=="broker-recovery")
    elif len(args)==3 and args[0]=="recovery-control":
        recovery_control(args[1],args[2])
    elif len(args)==4 and args[0]=="connector":
        assert run_bounded(connector_worker,(load(args[1]),args[2],args[3]),seconds=50) is Outcome.COMPLETED
    elif len(args)==2 and args[0]=="signal":
        load(args[1])
        publish_terminal(TERMINAL_PATH,"completed")
    elif len(args)==2 and args[0]=="verify":
        verify(args[1])
    elif len(args)==2 and args[0]=="persist":
        persist(args[1])
    else:
        raise SystemExit("Invalid disposable JSON role")


if __name__=="__main__":
    main()
