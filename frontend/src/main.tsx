import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Status = "queued"|"running"|"cancelling"|"completed"|"cancelled"|"failed";
type Mode = "clean"|"defective";
type Job = {id:string; mode:Mode; status:Status; created_at:string; updated_at:string; failure_code:string|null};
type Run = {id:string; defective:boolean; state_count:number; finding_count:number};
type Event = {sequence:number; status:Status; reason:string; occurred_at:string};
type Graph = {states:{id:string; heading:string; url:string; status:number}[]; transitions:{from:string;to:string;kind:string}[]};
type Finding = {state_id:string;url:string;classification:string;actual:string[];path:string[];replay_details:{matches:boolean}[];evidence:{file:string;sha256:string;bytes:number}[]};
type Items<T> = {items:T[]};
class ApiError extends Error {
  constructor(public status:number) { super("HTTP "+status); }
}
async function api<T>(token:string,path:string,options:RequestInit={}):Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization","Bearer "+token);
  const r = await fetch("/api/v1"+path,{...options,headers,cache:"no-store"});
  if(!r.ok) throw new ApiError(r.status);
  return r.json() as Promise<T>;
}
const errorText = (err:unknown) => err instanceof ApiError ? "Request failed: "+err.message : "Connection unavailable. Retry.";
const date = (value:string) => new Date(value).toLocaleString();
const short = (value:string) => value.slice(0,8);
function newKey():string {
  // getRandomValues is also available on the isolated HTTP test origin.
  const bytes=crypto.getRandomValues(new Uint8Array(16));
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const h=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
  return [h.slice(0,8),h.slice(8,12),h.slice(12,16),h.slice(16,20),h.slice(20)].join("-");
}
function Badge({status}:{status:string}) {return <span className={"badge "+status}>{status}</span>}
function Login({connect}:{connect:(token:string)=>void}) {
  const [token,setToken]=useState(""), [error,setError]=useState(""), [busy,setBusy]=useState(false);
  async function submit(e:FormEvent) {
    e.preventDefault();setBusy(true);setError("");
    try {await api<Items<Job>>(token,"/jobs");connect(token)}
    catch(err){setError(errorText(err))}finally{setBusy(false)}
  }
  return <main className="login panel"><p className="brand">QAForge</p><p className="eyebrow">LOCAL WORKSPACE</p><h1>Autonomous QA, under your control.</h1>
    <p className="muted">Enter the local operator token. It stays in memory and is discarded on refresh.</p>
    <form onSubmit={submit}><label htmlFor="token">Operator token</label><input id="token" type="password" autoComplete="off" required value={token} onChange={e=>setToken(e.target.value)}/><button className="primary" disabled={busy}>Connect</button></form>
    {error&&<p role="alert" className="error">{error}</p>}</main>
}
function Results({token,id}:{token:string;id:string}) {
  const [graph,setGraph]=useState<Graph|null>(null),[findings,setFindings]=useState<Finding[]|null>(null),[error,setError]=useState(""),[retry,setRetry]=useState(0);
  useEffect(()=>{
    const c=new AbortController();setError("");
    Promise.all([api<Graph>(token,"/runs/"+id+"/graph",{signal:c.signal}),api<Items<Finding>>(token,"/runs/"+id+"/findings",{signal:c.signal})])
      .then(([g,f])=>{if(!c.signal.aborted){setGraph(g);setFindings(f.items)}})
      .catch(e=>{if(!c.signal.aborted)setError(errorText(e))});
    return ()=>c.abort();
  },[token,id,retry]);
  if(error)return <section className="panel error" role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>Retry</button></section>;
  if(!graph||!findings)return <section className="panel" role="status">Loading results...</section>;
  const labels=new Map(graph.states.map(s=>[s.id,s.heading]));
  return <>
    <div className="metrics"><div><span>Discovered states</span><strong data-testid="state-count">{graph.states.length}</strong></div><div><span>Verified transitions</span><strong>{graph.transitions.length}</strong></div><div><span>Confirmed findings</span><strong data-testid="finding-count">{findings.filter(f=>f.classification==="confirmed").length}</strong></div></div>
    <section className="panel"><h2>Findings</h2>{!findings.length&&<p className="muted">No findings in this run.</p>}
      {findings.map((f,i)=><article className="finding" key={f.state_id+i}><Badge status={f.classification}/><h3>{f.actual.join(" · ")}</h3><p className="mono">{f.url}</p><p>Matching replays: {f.replay_details.filter(r=>r.matches).length}/{f.replay_details.length}</p>
        <details><summary>Reproduction path and evidence</summary><ol>{f.path.map((p,n)=><li className="mono" key={n}>{p}</li>)}</ol>{f.evidence.map(e=><div className="evidence" key={e.sha256}><b>Local PNG · {e.bytes} bytes</b><p className="mono">{e.file}</p><p className="mono">SHA-256: {e.sha256}</p></div>)}<small>PNG files remain in the local operator artifact folder.</small></details>
      </article>)}</section>
    <section className="panel"><h2>State graph</h2><p className="muted">Observed states and verified clicks. Not total application coverage.</p><div className="nodes">{graph.states.map(s=><div className="node" key={s.id}><b>{s.heading}</b><span>HTTP {s.status}</span><small>{s.url}</small></div>)}</div>
      <div className="table-scroll"><table><thead><tr><th>From</th><th>To</th><th>Action</th></tr></thead><tbody>{graph.transitions.map((e,i)=><tr key={i}><td>{labels.get(e.from)}</td><td>{labels.get(e.to)}</td><td>{e.kind}</td></tr>)}</tbody></table></div></section>
  </>
}
function JobDetail({token,id,refresh}:{token:string;id:string;refresh:()=>void}) {
  const [job,setJob]=useState<Job|null>(null),[events,setEvents]=useState<Event[]>([]),[error,setError]=useState(""),[actionError,setActionError]=useState(""),[busy,setBusy]=useState(false);
  useEffect(()=>{
    const c=new AbortController();let timer:ReturnType<typeof setTimeout>;let cursor=0;
    async function poll(){
      try{
        const [j,e]=await Promise.all([api<Job>(token,"/jobs/"+id,{signal:c.signal}),api<Items<Event>>(token,"/jobs/"+id+"/events?after="+cursor,{signal:c.signal})]);
        if(c.signal.aborted)return;
        setJob(j);setError("");
        if(e.items.length){cursor=e.items[e.items.length-1].sequence;setEvents(prev=>[...prev,...e.items])}
      }catch(e){if(!c.signal.aborted)setError(errorText(e))}
      if(!c.signal.aborted)timer=setTimeout(poll,1200);
    }
    void poll();return()=>{c.abort();clearTimeout(timer)};
  },[token,id]);
  async function cancel(){setBusy(true);setActionError("");try{await api<Job>(token,"/jobs/"+id+"/cancel",{method:"POST"});refresh()}catch(e){setActionError(errorText(e))}finally{setBusy(false)}}
  return <><section className="panel"><div className="section-head"><div><p className="eyebrow">SELECTED JOB</p><h2>{job?job.mode+" fixture":"Loading job..."}</h2><p className="mono muted">{id}</p></div>{job&&<span data-testid="job-status"><Badge status={job.status}/></span>}</div>
    {job&&<><p className="muted">Updated {date(job.updated_at)}</p>{job.failure_code&&<p className="error">{job.failure_code}</p>}{job.status==="queued"&&<p className="notice">Waiting for the local host dispatcher.</p>}{(job.status==="queued"||job.status==="running")&&<button className="danger" disabled={busy} onClick={cancel}>Cancel job</button>}</>}
    {(error||actionError)&&<p role="alert" className="error">{error||actionError}</p>}</section>
    <section className="panel"><h2>Event timeline</h2>{!events.length&&<p className="muted">Waiting for events...</p>}<ol className="timeline" data-testid="events">{events.map(e=><li key={e.sequence}><b>#{e.sequence} · {e.status}</b><span>{e.reason}</span><small>{date(e.occurred_at)}</small></li>)}</ol></section>
    {job?.status==="completed"&&<Results token={token} id={id}/>}</>
}
function Dashboard({token,logout}:{token:string;logout:()=>void}){
  const [jobs,setJobs]=useState<Job[]>([]),[runs,setRuns]=useState<Run[]>([]),[selected,setSelected]=useState<{id:string;kind:"job"|"run"}|null>(null),[mode,setMode]=useState<Mode>("defective"),[error,setError]=useState(""),[actionError,setActionError]=useState(""),[busy,setBusy]=useState(false),[version,setVersion]=useState(0),[loaded,setLoaded]=useState(false);
  const pending=useRef<{key:string;mode:Mode}|null>(null);
  useEffect(()=>{
    const c=new AbortController();let timer:ReturnType<typeof setTimeout>;
    async function poll(){try{
      const [j,r]=await Promise.all([api<Items<Job>>(token,"/jobs",{signal:c.signal}),api<Items<Run>>(token,"/runs",{signal:c.signal})]);
      if(c.signal.aborted)return;setJobs(j.items);setRuns(r.items);setError("");setLoaded(true);
      setSelected(prev=>prev??(j.items[0]?{id:j.items[0].id,kind:"job"}:r.items[0]?{id:r.items[0].id,kind:"run"}:null));
    }catch(e){if(!c.signal.aborted)setError(errorText(e))}
    if(!c.signal.aborted)timer=setTimeout(poll,1500)}
    void poll();return()=>{c.abort();clearTimeout(timer)};
  },[token,version]);
  async function start(){
    if(busy)return;
    if(!pending.current)pending.current={key:newKey(),mode};
    const intent=pending.current;setBusy(true);setActionError("");
    try{const j=await api<Job>(token,"/jobs",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({mode:intent.mode})});pending.current=null;setSelected({id:j.id,kind:"job"});setVersion(n=>n+1)}
    catch(e){if(e instanceof ApiError&&e.status>=400&&e.status<500)pending.current=null;setActionError(errorText(e))}finally{setBusy(false)}
  }
  return <><header><div className="brand">QAForge <small>M1 / Local</small></div><button onClick={logout}>Disconnect</button></header><main className="shell">
    <div className="hero"><div><p className="eyebrow">AUTONOMOUS TESTING · FIXTURE WORKSPACE</p><h1>Execution control</h1><p className="muted">Real persisted data. No external targets enabled.</p></div><span className="scope">Isolated demo only</span></div>
    <section className="panel create"><div><h2>New fixture job</h2><p className="muted">Queue a bounded run with the local dispatcher.</p></div><div className="controls"><label htmlFor="mode">Fixture mode</label><select id="mode" value={mode} disabled={busy||pending.current!==null} onChange={e=>setMode(e.target.value as Mode)}><option value="defective">Defective</option><option value="clean">Clean</option></select><button className="primary" onClick={start} disabled={busy}>{busy?"Submitting...":pending.current?"Retry job":"Start job"}</button></div>{actionError&&<p role="alert" className="error">{actionError}</p>}</section>
    {error&&<p role="alert" className="error">{error} · Retrying</p>}
    <div className="workspace"><aside><section className="panel"><h2>Jobs</h2><p className="muted">Latest {jobs.length} jobs</p>{!loaded?<p>Loading...</p>:!jobs.length&&<p className="muted">No jobs yet.</p>}
      {jobs.map(j=><button className={"run-item "+(selected?.id===j.id&&selected.kind==="job"?"selected":"")} data-job-id={j.id} key={j.id} onClick={()=>setSelected({id:j.id,kind:"job"})}><span><b>{j.mode} · {short(j.id)}</b><small>{date(j.created_at)}</small></span><Badge status={j.status}/></button>)}</section>
      <section className="panel"><h2>Saved reports</h2>{loaded&&!runs.length&&<p className="muted">No saved reports.</p>}{runs.map(r=><button className={"run-item "+(selected?.id===r.id&&selected.kind==="run"?"selected":"")} key={r.id} onClick={()=>setSelected({id:r.id,kind:"run"})}><span><b>{r.defective?"Defective":"Clean"} · {short(r.id)}</b><small>{r.state_count} states · {r.finding_count} findings</small></span></button>)}</section></aside>
      <div className="detail">{selected?selected.kind==="job"?<JobDetail key={selected.id} token={token} id={selected.id} refresh={()=>setVersion(n=>n+1)}/>:<Results key={selected.id} token={token} id={selected.id}/>:<section className="panel muted">Select a job or saved report.</section>}</div></div>
  </main></>
}
function App(){const [token,setToken]=useState("");return token?<Dashboard token={token} logout={()=>setToken("")}/>:<Login connect={setToken}/>}
createRoot(document.getElementById("root")!).render(<App/>);
