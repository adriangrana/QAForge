import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { LifecyclePipeline, ExecutionPipeline } from "./execution";
import type { ActivityEvent } from "./execution";
import { ProjectInsights } from "./insights";
import { TargetConfiguration } from "./targets";
import { LabRuns } from "./labRuns";
import { StaticReports } from "./staticReports";
import { TestLibrary } from "./testLibrary";
import { TestSuites } from "./testSuites";
import { Regressions } from "./regressions";
import { ApiTesting } from "./apiTesting";
import { ApiJsonOutcome, type ApiJsonResult } from "./apiJsonJobs";
import { errorText, humanizeEnum, isDefinitiveRejection, plural, toApiError } from "./ui";

type Status = "queued"|"running"|"cancelling"|"completed"|"cancelled"|"failed";
type Mode = "clean"|"defective";
type ReplayResult = {kind?:"navigation";outcome:string;path:string[];observations:{http_status:number;signals:string[]}[];actions:number;expected:string[]} | {kind:"form";outcome:string;case_id:string;observations:number[];actions:number;expected_status:number;original_status:number};
type Budget = {max_actions:number;max_states:number;max_requests:number;seconds:number};
const budgetDefaults:Budget={max_actions:60,max_states:10,max_requests:100,seconds:45};
type FormSuite = {contract:string;cases:{id:string;expected:number;observed:number;replays:number[];classification:string;evidence?:{file:string;sha256:string;bytes:number;replay:number}[];evidence_omission?:string|null}[]};
type Project = Budget & {id:string;name:string;scope_version:string;scope:{version:string;origin:string;routes:string[];methods:string[];write_routes:string[];external_targets:boolean}};
type Environment = Project & {project_id:string;is_default:boolean};
const defaultProjectId="00000000-0000-4000-8000-000000000001";
type Frontier = {version:string;states_observed:number;transitions_verified:number;pending:{kind:string;path:string[]}[];dialog_pending:boolean;navigation_complete:boolean};
type Job = Budget & {job_kind:"browser"|"api_json";api_result:ApiJsonResult|null;api_result_sha256:string|null;frontier:Frontier|null;project_id:string;environment_id:string;source_run_id:string|null;source_state_id:string|null;replay_result:ReplayResult|null;id:string; mode:Mode; status:Status; created_at:string; updated_at:string; failure_code:string|null};
type Run = {project_id:string;environment_id:string;id:string;imported_at:string;defective:boolean;state_count:number;finding_count:number;form_finding_count:number};
type ReportPage = "explorer"|"findings"|"reports";
type Page = "overview"|"projects"|"environments"|"runs"|"new"|"settings"|"library"|"suites"|"regressions"|"api-testing"|ReportPage;
type NavPage = Exclude<Page,"new">;
type Event = {sequence:number; status:Status; reason:string; occurred_at:string};
type Graph = {frontier?:Frontier|null;states:{id:string; heading:string; url:string; status:number;semantic?:{kind:string;id:string;open:boolean}}[]; transitions:{from:string;to:string;kind:string;action?:{kind:string;control_id:string;dialog_id:string}}[]};
type Finding = {state_id:string;url:string;classification:string;actual:string[];path:string[];replay_details:{matches:boolean}[];evidence:{file:string;sha256:string;bytes:number}[]};
type Items<T> = {items:T[]};
const VALID_PAGES:readonly Page[]=["overview","projects","environments","runs","new","settings","library","suites","regressions","api-testing","explorer","findings","reports"];
const UUID_RE=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
type NavHash={page:Page;projectId:string;environmentId:string;reportTab:"fixture"|"static";staticSessionId:string};
function readNavHash():NavHash{
  const raw=window.location.hash.replace(/^#/,"");
  const params=new URLSearchParams(raw);
  const p=params.get("page") as Page|null;
  const page=p&&VALID_PAGES.includes(p)?p:"runs";
  const proj=params.get("project");
  const projectId=proj&&UUID_RE.test(proj)?proj:defaultProjectId;
  const env=params.get("env");
  const environmentId=env==="all"||(env&&UUID_RE.test(env))?env:projectId;
  const reportTab=params.get("tab")==="static"?"static":"fixture";
  const sess=params.get("session");
  const staticSessionId=sess&&UUID_RE.test(sess)?sess:"";
  return {page,projectId,environmentId,reportTab,staticSessionId};
}
function writeNavHash(state:NavHash){
  const params=new URLSearchParams();
  params.set("page",state.page);
  params.set("project",state.projectId);
  params.set("env",state.environmentId);
  if(state.page==="reports"){
    params.set("tab",state.reportTab);
    if(state.reportTab==="static"&&state.staticSessionId)params.set("session",state.staticSessionId);
  }
  const next="#"+params.toString();
  if(window.location.hash!==next)window.history.replaceState(null,"",next);
}
async function api<T>(token:string,path:string,options:RequestInit={}):Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization","Bearer "+token);
  const r = await fetch("/api/v1"+path,{...options,headers,cache:"no-store"});
  if(!r.ok) throw await toApiError(r);
  return r.json() as Promise<T>;
}
const date = (value:string) => new Date(value).toLocaleString();
const short = (value:string) => value.slice(0,8);
function newKey():string {
  // getRandomValues is also available on the isolated HTTP test origin.
  const bytes=crypto.getRandomValues(new Uint8Array(16));
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const h=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
  return [h.slice(0,8),h.slice(8,12),h.slice(12,16),h.slice(16,20),h.slice(20)].join("-");
}
function NavIcon({name}:{name:NavPage}) {
  const icons:Record<NavPage,ReactNode>={
    overview:<><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    projects:<path d="M3 7V5h7l2 3h9v12H3z"/>,
    environments:<><path d="m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5"/></>,
    runs:<><rect x="4" y="3" width="16" height="18" rx="2"/><path d="m10 8 6 4-6 4z"/></>,
    explorer:<><rect x="9" y="2" width="6" height="5" rx="1"/><rect x="2" y="17" width="6" height="5" rx="1"/><rect x="16" y="17" width="6" height="5" rx="1"/><path d="M12 7v5M5 17v-5h14v5"/></>,
    findings:<><rect x="7" y="7" width="10" height="14" rx="5"/><path d="m9 7-2-4m8 4 2-4M3 10h4m10 0h4M3 15h4m10 0h4M3 20l5-3m8 0 5 3M12 11v9"/></>,
    "api-testing":<><path d="m8 6-5 6 5 6m8-12 5 6-5 6m-2-15-4 18"/></>,
    regressions:<><path d="M4 12a8 8 0 1 1 2 5M4 12V6m0 6h6M12 8v5l3 2"/></>,
    suites:<><rect x="4" y="3" width="16" height="18" rx="2"/><path d="m7 8 1 1 2-2m2 1h5m-10 5 1 1 2-2m2 1h5m-10 5 1 1 2-2m2 1h5"/></>,
    library:<><path d="M4 3h4v18H4zM10 3h4v18h-4zM16 4l4-1 3 17-4 1z"/></>,
    reports:<><path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6"/></>,
    settings:<><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2" fill="white"/><circle cx="16" cy="12" r="2" fill="white"/><circle cx="10" cy="18" r="2" fill="white"/></>
  };
  return <svg className="nav-symbol" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icons[name]}</svg>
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
function EvidencePreview({token,id,digest}:{token:string;id:string;digest:string}) {
  const [url,setUrl]=useState(""),[status,setStatus]=useState(""),[attempt,setAttempt]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();let objectUrl="";
    setUrl("");setStatus("Loading screenshot...");
    fetch("/api/v1/runs/"+encodeURIComponent(id)+"/evidence/"+encodeURIComponent(digest),{
      headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal
    }).then(async r=>{
      if(r.status===404){if(!controller.signal.aborted)setStatus("Image not stored yet. Local evidence metadata is retained.");return}
      if(!r.ok||r.headers.get("content-type")!=="image/png")throw new Error("Image request failed");
      const blob=await r.blob();
      if(controller.signal.aborted)return;
      objectUrl=URL.createObjectURL(blob);setUrl(objectUrl);setStatus("");
    }).catch(()=>{if(!controller.signal.aborted)setStatus("Screenshot unavailable. Retry.")});
    return()=>{controller.abort();if(objectUrl)URL.revokeObjectURL(objectUrl)};
  },[token,id,digest,attempt]);
  return url?<div className="preview"><img src={url} alt="Captured fixture screenshot" data-testid="evidence-image"/><a href={url} download={digest+".png"}>Download PNG</a></div>:<p className="muted">{status} <button onClick={()=>setAttempt(n=>n+1)}>Retry image</button></p>
}
function StateGraph({graph,findings}:{graph:Graph;findings:Finding[]}) {
  const [selected,setSelected]=useState<string|null>(null);
  const states=graph.states;
  const active=states.find(s=>s.id===selected);
  const baseStates=states.filter(s=>!s.semantic);
  const semanticStates=states.filter(s=>s.semantic);
  const positions=new Map(baseStates.map((s,i)=>[s.id,{x:i===0?300:100+(i-1)*200,y:i===0?60:230}]));
  semanticStates.forEach((s,i)=>{const parent=graph.transitions.find(t=>t.to===s.id&&t.kind==="verified_semantic_click");const p=parent?positions.get(parent.from):undefined;positions.set(s.id,{x:p?.x??300,y:380+i*100})});
  const graphHeight=semanticStates.length?450+(semanticStates.length-1)*100:300;
  const defects=new Set(findings.filter(f=>f.classification==="confirmed").map(f=>f.state_id));
  const neighbors=active?graph.transitions.filter(t=>t.from===active.id||t.to===active.id):graph.transitions;
  return <section className="panel"><div className="section-head"><div><h2>State graph</h2><p className="muted">Observed navigation and in-page states. Select a node to inspect verified transitions.</p></div><button onClick={()=>setSelected(null)}>Reset selection</button></div>
    <svg viewBox={"0 0 600 "+graphHeight} className={"graph-svg"+(semanticStates.length?" semantic-graph":"")} role="group" aria-label="Observed navigation graph">
      <defs><marker id="state-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 L10 5 L0 10z" className="edge-arrow"/></marker></defs>
      {graph.transitions.map((e,i)=>{
        const a=positions.get(e.from),b=positions.get(e.to);if(!a||!b)return null;
        const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy);if(!len)return null;
        const ux=dx/len,uy=dy/len,nx=-uy,ny=ux;
        const offset=graph.transitions.some(t=>t.from===e.to&&t.to===e.from)?12:0;
        const inset=(Math.min(76/Math.max(Math.abs(ux),0.001),30/Math.max(Math.abs(uy),0.001)))+7;
        return <line key={i} x1={a.x+ux*inset+nx*offset} y1={a.y+uy*inset+ny*offset} x2={b.x-ux*inset+nx*offset} y2={b.y-uy*inset+ny*offset} markerEnd="url(#state-arrow)" className={"graph-edge "+(e.kind==="verified_semantic_click"?"semantic-edge ":"")+(selected&&!neighbors.includes(e)?"dim":"")}/>;
      })}
      {states.map(s=>{const p=positions.get(s.id)!;return <g key={s.id} role="button" tabIndex={0} aria-label={"Inspect "+s.heading} aria-pressed={selected===s.id} onClick={()=>setSelected(s.id)} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();setSelected(s.id)}}} className={"graph-node "+(s.semantic?"semantic-node ":"")+(defects.has(s.id)?"defect ":"")+(selected===s.id?"active":"")}>
        <rect x={p.x-76} y={p.y-30} width={152} height={60} rx={10}/><text x={p.x} y={p.y-5} textAnchor="middle">{s.heading}</text><text x={p.x} y={p.y+15} textAnchor="middle" className="graph-sub">{s.semantic?"Dialog · same URL":defects.has(s.id)?"Confirmed defect":"HTTP "+s.status}</text>
      </g>})}
    </svg>
    {active&&<div className="node selected-node" data-testid="selected-state"><b>{active.heading} · {active.semantic?"In-page state":"HTTP "+active.status}</b><small>{active.url}</small>{active.semantic&&<p data-testid="semantic-state-detail">Dialog open · Same URL · No navigation request. Source document HTTP {active.status}.</p>}<p>{plural(neighbors.length,"connected transition")} · {plural(findings.filter(f=>f.state_id===active.id).length,"finding")}</p></div>}
    <div className="table-scroll"><table><thead><tr><th>From</th><th>To</th><th>Action</th></tr></thead><tbody>{neighbors.map((e,i)=><tr key={i}><td>{states.find(s=>s.id===e.from)?.heading}</td><td>{states.find(s=>s.id===e.to)?.heading}</td><td>{humanizeEnum(e.kind)}</td></tr>)}</tbody></table></div>
  </section>
}
function RegressionDownload({token,id,stateId,formCase=false}:{token:string;id:string;stateId:string;formCase?:boolean}) {
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  async function download(){
    setBusy(true);setError("");
    try{
      const response=await fetch("/api/v1/runs/"+encodeURIComponent(id)+(formCase?"/forms/":"/findings/")+encodeURIComponent(stateId)+"/regression",{headers:{Authorization:"Bearer "+token},cache:"no-store"});
      if(!response.ok)throw await toApiError(response);
      const url=URL.createObjectURL(await response.blob());
      const a=document.createElement("a");a.href=url;a.download="qaforge-"+(formCase?"form-":"")+stateId+".spec.ts";document.body.appendChild(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  }
  return <div><button disabled={busy} onClick={download}>{busy?"Exporting...":formCase?"Export form Playwright test":"Export Playwright test"}</button><p className="muted">Generated regression for the isolated fixture. Export does not mean this individual test has passed.</p>{error&&<p role="alert" className="error">{error}</p>}</div>
}
function ReplayFinding({token,id,stateId,onQueued,formCase=false}:{token:string;id:string;stateId:string;onQueued:(id:string)=>void;formCase?:boolean}) {
  const [mode,setMode]=useState<Mode>("defective"),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const pending=useRef<{key:string;mode:Mode}|null>(null);
  async function replay(){
    if(!pending.current)pending.current={key:newKey(),mode};
    const intent=pending.current;setBusy(true);setError("");
    try{
      const job=await api<Job>(token,"/runs/"+id+(formCase?"/forms/":"/findings/")+encodeURIComponent(stateId)+"/replay",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({mode:intent.mode})});
      pending.current=null;onQueued(job.id);
    }catch(e){if(isDefinitiveRejection(e))pending.current=null;setError(errorText(e))}
    finally{setBusy(false)}
  }
  return <div className="controls"><label>Replay fixture <select aria-label={formCase?"Replay form fixture":"Replay fixture"} value={mode} disabled={busy||pending.current!==null} onChange={e=>setMode(e.target.value as Mode)}><option value="defective">Defective</option><option value="clean">Clean</option></select></label><button disabled={busy} onClick={replay}>{pending.current?"Retry replay":formCase?"Replay form finding":"Replay finding"}</button>{error&&<p role="alert" className="error">{error}</p>}</div>
}
function ReplayOutcome({result}:{result:ReplayResult}) {
  if(result.kind==="form")return <section className="panel"><h2>Focused form replay result</h2><p data-testid="replay-outcome"><Badge status={result.outcome}/></p><p>{result.actions} browser actions · 2 fresh contexts</p><p data-testid="form-replay-case">Case: {result.case_id} · Expected HTTP {result.expected_status} · Original HTTP {result.original_status}</p><ol>{result.observations.map((s,i)=><li key={i}>HTTP {s}</li>)}</ol><p className="muted">Not observed means the original contract violation was absent in this synthetic replay, not proof of a general fix.</p></section>;
  return <section className="panel"><h2>Focused replay result</h2><p data-testid="replay-outcome"><Badge status={result.outcome}/></p><p>{result.actions} navigation actions · 2 fresh contexts</p><p>Original signal: {result.expected.join(" · ")}</p><ol>{result.observations.map((o,i)=><li key={i}>HTTP {o.http_status} · {o.signals.join(" · ")||"No errors observed"}</li>)}</ol><p className="muted">Not observed means the original defect was absent in this fixture replay, not proof of a general fix.</p></section>
}
function FrontierPanel({frontier,partial=false}:{frontier:Frontier|null|undefined;partial?:boolean}) {
  const route=(url:string)=>url.replace(/^http:\/\/qaforge-demo\.invalid/,"")||"/";
  return <section className="panel" data-testid="exploration-frontier"><div className="section-head"><div><h2>Exploration frontier</h2><p className="muted">Observed navigation work, not total application coverage.</p></div>{frontier&&<span className={"badge "+(frontier.navigation_complete?"completed":"queued")}>{frontier.navigation_complete?"Navigation complete":"Pending work"}</span>}</div>
  {!frontier?<p className="muted">{partial?"No partial frontier was returned by the worker. Pending work is unknown.":"This historical report has no recorded frontier."}</p>:<><div className="trace-summary"><div><span className="field-caption">STATES OBSERVED</span><strong>{frontier.states_observed}</strong></div><div><span className="field-caption">VERIFIED TRANSITIONS</span><strong>{frontier.transitions_verified}</strong></div><div><span className="field-caption">PENDING OPERATIONS</span><strong data-testid="frontier-pending">{frontier.pending.length+Number(frontier.dialog_pending)}</strong></div></div>
  {frontier.pending.length>0&&<div className="table-scroll"><table><thead><tr><th>Operation</th><th>Recorded path</th></tr></thead><tbody>{frontier.pending.map((p,i)=><tr key={i}><td>Navigation</td><td className="mono">{["/",...p.path.map(route)].join(" → ")}</td></tr>)}</tbody></table></div>}
  {frontier.dialog_pending&&<p className="notice">Pending in-page operation: open Product details on /catalog.</p>}
  {frontier.navigation_complete&&<p className="muted">No pending navigation or approved dialog actions remain in the recorded fixture frontier.</p>}
  {partial&&<p className="muted">Incomplete execution. This is a terminal snapshot, not a resumable checkpoint or a claim that all tests passed.</p>}</>}
  </section>
}
function Results({token,id,onQueued,view="findings"}:{token:string;id:string;onQueued:(id:string)=>void;view?:"findings"|"graph"}) {
  const [graph,setGraph]=useState<Graph|null>(null),[findings,setFindings]=useState<Finding[]|null>(null),[forms,setForms]=useState<FormSuite|null>(null),[error,setError]=useState(""),[retry,setRetry]=useState(0);
  useEffect(()=>{
    const c=new AbortController();setError("");
    Promise.all([api<Graph>(token,"/runs/"+id+"/graph",{signal:c.signal}),api<Items<Finding>>(token,"/runs/"+id+"/findings",{signal:c.signal}),api<{suite:FormSuite|null}>(token,"/runs/"+id+"/forms",{signal:c.signal})])
      .then(([g,f,s])=>{if(!c.signal.aborted){setGraph(g);setFindings(f.items);setForms(s.suite)}})
      .catch(e=>{if(!c.signal.aborted)setError(errorText(e))});
    return ()=>c.abort();
  },[token,id,retry]);
  if(error)return <section className="panel error" role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>Retry</button></section>;
  if(!graph||!findings)return <section className="panel" role="status">Loading results...</section>;
  return <>
    <div className="metrics"><div><span>Discovered states</span><strong data-testid="state-count">{graph.states.length}</strong></div><div><span>Verified transitions</span><strong>{graph.transitions.length}</strong></div><div><span>Confirmed findings</span><strong data-testid="finding-count">{findings.filter(f=>f.classification==="confirmed").length+(forms?.cases.filter(f=>f.classification==="confirmed").length??0)}</strong></div></div>
    {view==="findings"&&<><section className="panel"><h2>Navigation findings</h2>{!findings.length&&<p className="muted">No navigation findings in this run.</p>}
      {findings.map((f,i)=><article className="finding" key={f.state_id+i}><Badge status={f.classification}/><h3>{f.actual.join(" · ")}</h3><p className="mono">{f.url}</p><p>Matching replays: {f.replay_details.filter(r=>r.matches).length}/{f.replay_details.length}</p>
        {f.classification==="confirmed"&&<><RegressionDownload token={token} id={id} stateId={f.state_id}/><ReplayFinding token={token} id={id} stateId={f.state_id} onQueued={onQueued}/></>}
        <details><summary>Reproduction path and evidence</summary><ol>{f.path.map((p,n)=><li className="mono" key={n}>{p}</li>)}</ol>{f.evidence.map(e=><div className="evidence" key={e.sha256}><EvidencePreview token={token} id={id} digest={e.sha256}/><b>PNG · {e.bytes} bytes</b><p className="mono">{e.file}</p><p className="mono">SHA-256: {e.sha256}</p></div>)}<small>Local files are also retained by the dispatcher.</small></details>
      </article>)}</section>
    {forms&&<section className="panel" data-testid="form-suite"><h2>Generated form tests</h2><p className="muted">Contract {forms.contract} · fresh contexts · synthetic values only</p><p data-testid="form-summary">{forms.cases.length} cases · {forms.cases.filter(c=>c.classification==="passed").length} passed · {forms.cases.filter(c=>c.classification==="confirmed").length} confirmed defects · {forms.cases.filter(c=>c.classification==="diverged").length} diverged</p><div className="table-scroll"><table><thead><tr><th>Case</th><th>Expected HTTP</th><th>Observed HTTP</th><th>Replays</th><th>Result</th></tr></thead><tbody>{forms.cases.map(c=><tr key={c.id}><td>{c.id}</td><td>{c.expected}</td><td>{c.observed}</td><td>{c.replays.join(" / ")||"—"}</td><td><Badge status={c.classification}/></td></tr>)}</tbody></table></div>{forms.cases.filter(c=>c.classification==="confirmed").map(c=><article className="finding" key={c.id}><Badge status={c.classification}/><h3>Form contract violation · {c.id}</h3><p>Expected HTTP {c.expected} · Observed HTTP {c.observed}</p><p className="muted">Reproductions: {c.replays.join(" / ")}</p><RegressionDownload token={token} id={id} stateId={c.id} formCase/><ReplayFinding token={token} id={id} stateId={c.id} onQueued={onQueued} formCase/><details><summary>Form evidence</summary>{c.evidence?.length?c.evidence.map(e=><div key={e.sha256} data-testid="form-evidence"><EvidencePreview token={token} id={id} digest={e.sha256}/><p className="muted">Second matching reproduction · {e.bytes} bytes</p><p className="mono">{e.sha256}</p></div>):<p className="muted">{c.evidence_omission??"Historical report without form screenshot."}</p>}</details></article>)}<p className="muted">Expected 400/409 responses are successful validation cases. The form contract finding uses recorded HTTP observations; confirmed form cases can export a regression test or replay the selected case. Confirmed form cases may include a screenshot of the second matching reproduction.</p></section>}
    </>}{view==="graph"&&<><StateGraph graph={graph} findings={findings}/><FrontierPanel frontier={graph.frontier}/></>}
  </>
}
function JsonReportDownload({token,run}:{token:string;run:Run}) {
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const request=useRef<AbortController|null>(null);
  useEffect(()=>()=>request.current?.abort(),[]);
  async function download(){
    const controller=new AbortController();request.current=controller;setBusy(true);setError("");
    try {
      const response=await fetch("/api/v1/runs/"+encodeURIComponent(run.id),{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal});
      if(!response.ok)throw await toApiError(response);
      const blob=await response.blob();
      const result=JSON.parse(await blob.text()) as {id:string;project_id:string;environment_id:string};
      if(controller.signal.aborted)return;
      if(result.id!==run.id||result.project_id!==run.project_id||result.environment_id!==run.environment_id)throw new Error("Report identity mismatch");
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");link.href=url;link.download="qaforge-"+run.id+".json";document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){if(!controller.signal.aborted)setError(errorText(e))}
    finally{if(!controller.signal.aborted)setBusy(false)}
  }
  return <><button className="primary" disabled={busy} onClick={download}>{busy?"Downloading...":"Download JSON report"}</button>{error&&<p role="alert" className="error">{error}</p>}</>
}
function ReportWorkspace({token,runs,loaded,initialId,onOpen}:{token:string;runs:Run[];loaded:boolean;initialId:string|undefined;onOpen:(id:string)=>void}) {
  const [chosen,setChosen]=useState(initialId??"");
  const run=runs.find(r=>r.id===chosen)??runs[0];
  if(!loaded)return <section className="panel" role="status">Loading project results...</section>;
  if(!run)return <section className="panel empty"><h2>No completed reports</h2><p>Run a fixture exploration to populate this workspace.</p></section>;
  return <div data-testid="report-workspace">
    <section className="panel report-toolbar"><div><h2>Source execution</h2><p className="muted">Choose a persisted report from this project's recent history (up to 50). Results are specific to the selected execution.</p><label className="filter-label">Source report<select aria-label="Source report" value={run.id} onChange={e=>setChosen(e.target.value)}>{runs.map(r=><option key={r.id} value={r.id}>{r.defective?"Defective":"Clean"} · {short(r.id)} · {date(r.imported_at)}</option>)}</select></label><p className="mono muted">{run.id}</p></div><button onClick={()=>onOpen(run.id)}>Open in Test runs</button></section>
    <>
      <div className="metrics"><div><span>States discovered</span><strong>{run.state_count}</strong></div><div><span>Navigation findings</span><strong>{run.finding_count}</strong></div><div><span>Confirmed form defects</span><strong>{run.form_finding_count}</strong></div></div>
      <section className="panel"><div className="section-head"><div><h2>Execution report</h2><p className="muted">Persisted JSON · {run.defective?"Defective fixture":"Clean fixture"} · {date(run.imported_at)}</p></div><JsonReportDownload key={run.id} token={token} run={run}/></div><p>The download contains the stored report and its metadata, including the recorded report digest. PNG files are available in the source run's Findings &amp; tests tab and are not embedded in this JSON.</p><p className="muted">This is a per-execution report, not a cross-run trend or an application-wide coverage estimate.</p></section>
    </>
  </div>
}
function ReportsSection({token,projectId,environmentId,runs,loaded,initialId,tab,onTabChange,initialSessionId,onSelectSession,onOpen}:{token:string;projectId:string;environmentId:string;runs:Run[];loaded:boolean;initialId:string|undefined;tab:"fixture"|"static";onTabChange:(tab:"fixture"|"static")=>void;initialSessionId?:string;onSelectSession:(sessionId:string)=>void;onOpen:(id:string)=>void}){
  const scopeKey=projectId+"/"+environmentId;
  return <><nav className="detail-tabs" aria-label="Report type"><button aria-pressed={tab==="fixture"} onClick={()=>onTabChange("fixture")}>Fixture reports</button><button aria-pressed={tab==="static"} onClick={()=>onTabChange("static")}>Static observations</button></nav>
    {tab==="fixture"?<ReportWorkspace key={scopeKey} token={token} runs={runs} loaded={loaded} initialId={initialId} onOpen={onOpen}/>:<StaticReports key={scopeKey} token={token} projectId={projectId} environmentId={environmentId} initialSessionId={initialSessionId} onSelectSession={onSelectSession}/>}</>;
}
function RobotActivity({token,id,status,onInspectResults}:{token:string;id:string;status:string|null;onInspectResults?:()=>void}) {
  const [items,setItems]=useState<ActivityEvent[]>([]),[error,setError]=useState(""),[loaded,setLoaded]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();let cursor=0;let timer:ReturnType<typeof setTimeout>;
    async function poll(){
      try{
        const batch=await api<Items<ActivityEvent>>(token,"/jobs/"+id+"/activity?after="+cursor,{signal:controller.signal});
        if(controller.signal.aborted)return;
        if(batch.items.length){cursor=batch.items[batch.items.length-1].sequence;setItems(prev=>[...prev,...batch.items])}
        setLoaded(true);setError("");
        timer=setTimeout(poll,batch.items.length===100?0:1000);
      }catch(e){if(!controller.signal.aborted){setError(errorText(e));timer=setTimeout(poll,1500)}}
    }
    void poll();return()=>{controller.abort();clearTimeout(timer)};
  },[token,id]);
  return <ExecutionPipeline items={items} status={status} loaded={loaded} error={error} onInspectResults={onInspectResults}/>
}
function JobDetail({token,id,refresh,onQueued}:{token:string;id:string;refresh:()=>void;onQueued:(id:string)=>void}) {
  const [view,setView]=useState<"activity"|"findings"|"graph"|"replay"|"api-result">("activity");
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
  return <><section className="panel"><div className="section-head"><div><p className="eyebrow">SELECTED JOB</p><h2>{job?humanizeEnum(job.mode)+(job.job_kind==="api_json"?" JSON contract":job.source_run_id?" replay":" fixture"):"Loading job..."}</h2><p className="mono muted">{id}</p></div>{job&&<span data-testid="job-status"><Badge status={job.status}/></span>}</div>
    {job&&<><p className="muted">Updated {date(job.updated_at)}</p>{job.failure_code&&<p className="error">{job.failure_code==="budget_exhausted"?"Budget exhausted — incomplete run; no final report or coverage claim.":humanizeEnum(job.failure_code)}</p>}<p data-testid="job-budget" className="muted">Limits: {plural(job.max_actions,"action")} · {plural(job.max_states,"state")} · {plural(job.max_requests,"request")} · {job.seconds}s</p>{job.status==="queued"&&<p className="notice">Waiting for the local host dispatcher.</p>}{job.status==="cancelling"&&<p className="notice" role="status">Stop requested. Waiting for the dispatcher to confirm worker container removal.</p>}{job.status==="cancelled"&&<p className="muted" data-testid="cancelled-notice">Execution cancelled. No completed report is available. Recorded activity remains available below.</p>}{(job.status==="queued"||job.status==="running")&&<button className="danger" disabled={busy} onClick={cancel}>Cancel job</button>}</>}
    {(error||actionError)&&<p role="alert" className="error">{error||actionError}</p>}</section>
    <nav className="detail-tabs" aria-label="Run details">{(["activity",...(job?.status==="completed"?(job.job_kind==="api_json"?["api-result"]:job.source_run_id?["replay"]:["findings","graph"]):[])] as const).map(v=><button key={v} aria-pressed={view===v} onClick={()=>setView(v as typeof view)}>{v==="activity"?"Activity":v==="findings"?"Findings & tests":v==="graph"?"State explorer":v==="api-result"?"JSON contract result":"Replay result"}</button>)}</nav>
    {view==="activity"&&<><LifecyclePipeline events={events} status={job?.status??null}/>{job?.job_kind==="api_json"?<p className="muted">JSON jobs expose durable lifecycle events, not browser activity.</p>:<RobotActivity key={id} token={token} id={id} status={job?.status??null} onInspectResults={job?.status==="completed"?()=>setView(job.source_run_id?"replay":"findings"):undefined}/>}{job?.job_kind==="browser"&&job.failure_code==="budget_exhausted"&&!job.source_run_id&&<FrontierPanel frontier={job.frontier} partial/>}</>}
    {job?.source_run_id&&<p className="muted">Source run: {job.source_run_id}</p>}{job?.status==="completed"&&(job.job_kind==="api_json"?(view==="api-result"&&job.api_result&&<ApiJsonOutcome result={job.api_result} digest={job.api_result_sha256}/>):job.source_run_id?(view==="replay"&&job.replay_result&&<ReplayOutcome result={job.replay_result}/>):((view==="findings"||view==="graph")&&<Results token={token} id={id} onQueued={onQueued} view={view}/>))}</>
}
function Dashboard({token,logout}:{token:string;logout:()=>void}){
  const initialNav=useRef<NavHash>(readNavHash());
  const [jobs,setJobs]=useState<Job[]>([]),[runs,setRuns]=useState<Run[]>([]),[selected,setSelected]=useState<{id:string;kind:"job"|"run"}|null>(null),[mode,setMode]=useState<Mode>("defective"),[error,setError]=useState(""),[actionError,setActionError]=useState(""),[busy,setBusy]=useState(false),[version,setVersion]=useState(0),[loaded,setLoaded]=useState(false);
  const [budget,setBudget]=useState<Budget>({...budgetDefaults});
  const [page,setPage]=useState<Page>(initialNav.current.page);
  const [reportTab,setReportTab]=useState<"fixture"|"static">(initialNav.current.reportTab);
  const [staticSessionId,setStaticSessionId]=useState(initialNav.current.staticSessionId);
  const [menuOpen,setMenuOpen]=useState(false);
  const menuToggleRef=useRef<HTMLButtonElement>(null);
  const closeMenuRef=useRef<HTMLButtonElement>(null);
  const [showProjectForm,setShowProjectForm]=useState(false),[showEnvForm,setShowEnvForm]=useState(false);
  const [projectBudget,setProjectBudget]=useState<Budget>({...budgetDefaults});
  const [query,setQuery]=useState(""),[statusFilter,setStatusFilter]=useState("all");
  const [reportView,setReportView]=useState<"findings"|"graph">("findings");
  const [projects,setProjects]=useState<Project[]>([]),[projectId,setProjectId]=useState(initialNav.current.projectId),[projectName,setProjectName]=useState(""),[newScope,setNewScope]=useState("http-demo-v1"),[creating,setCreating]=useState(false),[projectError,setProjectError]=useState("");
  const projectPending=useRef<{key:string;name:string;budget:Budget;scope:string}|null>(null);
  const [environments,setEnvironments]=useState<Environment[]>([]),[environmentId,setEnvironmentId]=useState(initialNav.current.environmentId);
  const [scopeValidated,setScopeValidated]=useState(false);
  const [envName,setEnvName]=useState(""),[envScope,setEnvScope]=useState("inherit"),[envBudget,setEnvBudget]=useState<Budget>({...budgetDefaults}),[envError,setEnvError]=useState("");
  const envPending=useRef<{key:string;projectId:string;name:string;scope:string;budget:Budget}|null>(null);
  const currentContext=useRef(projectId+"/"+environmentId);
  const project=projects.find(p=>p.id===projectId);
  const environment=environments.find(e=>e.id===environmentId&&e.project_id===projectId);
  const effective=environment??(environmentId==="all"?project:undefined);
  function defaults(p:Budget|undefined):Budget{return p?{max_actions:p.max_actions,max_states:p.max_states,max_requests:p.max_requests,seconds:p.seconds}:{...budgetDefaults}}
  function resetHistory(){setSelected(null);setJobs([]);setRuns([]);setLoaded(false);setQuery("");setStatusFilter("all");setReportView("findings");setStaticSessionId("")}
  function switchProject(p:Project){
    if(p.id===projectId)return;
    currentContext.current=p.id+"/"+p.id;
    setScopeValidated(false);
    setProjectId(p.id);setEnvironmentId(p.id);setEnvironments([]);setBudget(defaults(p));
    setEnvBudget(defaults(p));setEnvName("");setEnvScope("inherit");setEnvError("");setShowEnvForm(false);resetHistory();
  }
  function switchEnvironment(id:string, next?:Environment){
    if(id===environmentId)return;
    const target=next??environments.find(e=>e.id===id&&e.project_id===projectId);
    if(id!=="all"&&!target)return;
    currentContext.current=projectId+"/"+id;setEnvironmentId(id);setBudget(defaults(target??project));resetHistory();
  }
  function navigate(target:Page){
    setPage(target);
    setMenuOpen(false);
  }
  function openStaticReport(sessionId:string){
    setReportTab("static");
    setStaticSessionId(sessionId);
    setPage("reports");
    setMenuOpen(false);
  }
  useEffect(()=>{
    if(!scopeValidated)return;
    writeNavHash({page,projectId,environmentId,reportTab,staticSessionId});
  },[scopeValidated,page,projectId,environmentId,reportTab,staticSessionId]);
  useEffect(()=>{
    if(!menuOpen)return;
    closeMenuRef.current?.focus();
    const onKey=(e:KeyboardEvent)=>{
      if(e.key==="Escape"){
        e.preventDefault();
        setMenuOpen(false);
        menuToggleRef.current?.focus();
      }
    };
    window.addEventListener("keydown",onKey);
    return()=>window.removeEventListener("keydown",onKey);
  },[menuOpen]);
  const validBudget=Object.entries(budget).every(([key,v])=>Number.isInteger(v)&&v>=1&&v<=budgetDefaults[key as keyof Budget]);
  const pending=useRef<{key:string;mode:Mode;budget:Budget;projectId:string;environmentId:string}|null>(null);
  useEffect(()=>{
    const c=new AbortController();let timer:ReturnType<typeof setTimeout>;
    async function poll(){try{
      // Validate project first, then environment ownership, before querying scoped
      // jobs/runs so an invalid environment on the default project always recovers.
      const p=await api<Items<Project>>(token,"/projects",{signal:c.signal});
      if(c.signal.aborted||currentContext.current!==projectId+"/"+environmentId)return;
      const validProj=p.items.find(x=>x.id===projectId);
      if(!validProj&&p.items.length){
        const fallback=p.items.find(x=>x.id===defaultProjectId)??p.items[0];
        currentContext.current=fallback.id+"/"+fallback.id;
        setScopeValidated(false);
        setProjects(p.items);setProjectId(fallback.id);setEnvironmentId(fallback.id);setEnvironments([]);setBudget(defaults(fallback));resetHistory();
        return;
      }
      const e=await api<Items<Environment>>(token,"/projects/"+encodeURIComponent(projectId)+"/environments",{signal:c.signal});
      if(c.signal.aborted||currentContext.current!==projectId+"/"+environmentId)return;
      const validEnv=environmentId==="all"||e.items.some(x=>x.id===environmentId&&x.project_id===projectId);
      if(!validEnv&&e.items.length){
        const fallbackEnv=e.items.find(x=>x.is_default)??e.items[0];
        currentContext.current=projectId+"/"+fallbackEnv.id;
        setScopeValidated(false);
        setProjects(p.items);setEnvironments(e.items);setEnvironmentId(fallbackEnv.id);setBudget(defaults(fallbackEnv));resetHistory();
        return;
      }
      const filter="?project_id="+encodeURIComponent(projectId)+(environmentId==="all"?"":"&environment_id="+encodeURIComponent(environmentId));
      const [j,r]=await Promise.all([api<Items<Job>>(token,"/jobs"+filter,{signal:c.signal}),api<Items<Run>>(token,"/runs"+filter,{signal:c.signal})]);
      if(c.signal.aborted||currentContext.current!==projectId+"/"+environmentId)return;
      setJobs(j.items);setRuns(r.items);setProjects(p.items);setEnvironments(e.items);setError("");setLoaded(true);setScopeValidated(true);
      setSelected(prev=>prev??(j.items[0]?{id:j.items[0].id,kind:"job"}:r.items[0]?{id:r.items[0].id,kind:"run"}:null));
    }catch(e){
      if(c.signal.aborted)return;
      setError(errorText(e));
    }
    if(!c.signal.aborted)timer=setTimeout(poll,1500)}
    void poll();return()=>{c.abort();clearTimeout(timer)};
  },[token,version,projectId,environmentId]);
  async function createProject(){
    if(creating||busy||pending.current||envPending.current)return;
    if(!projectPending.current)projectPending.current={key:newKey(),name:projectName.trim(),budget:{...projectBudget},scope:newScope};
    const intent=projectPending.current;setCreating(true);setProjectError("");
    try{const p=await api<Project>(token,"/projects",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({name:intent.name,scope_version:intent.scope,...intent.budget})});projectPending.current=null;setProjectName("");setProjects(prev=>[...prev.filter(x=>x.id!==p.id),p]);switchProject(p);setShowProjectForm(false);setPage("projects");setVersion(n=>n+1)}catch(e){if(isDefinitiveRejection(e))projectPending.current=null;setProjectError(errorText(e))}finally{setCreating(false)}
  }
  const validEnvBudget=Object.entries(envBudget).every(([key,v])=>Number.isInteger(v)&&v>=1&&v<=budgetDefaults[key as keyof Budget]);
  async function createEnvironment(){
    if(creating||busy||!project||!scopeValidated||pending.current||projectPending.current)return;
    if(!envPending.current){
      if(!envName.trim()||!validEnvBudget)return;
      envPending.current={key:newKey(),projectId,name:envName.trim(),scope:envScope,budget:{...envBudget}};
    }
    const intent=envPending.current;setCreating(true);setEnvError("");
    try{
      const e=await api<Environment>(token,"/projects/"+encodeURIComponent(intent.projectId)+"/environments",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({name:intent.name,scope_version:intent.scope==="inherit"?null:intent.scope,...intent.budget})});
      envPending.current=null;setEnvName("");setEnvironments(prev=>[...prev.filter(x=>x.id!==e.id),e]);switchEnvironment(e.id,e);setShowEnvForm(false);setVersion(n=>n+1);
    }catch(e){if(isDefinitiveRejection(e))envPending.current=null;setEnvError(errorText(e))}finally{setCreating(false)}
  }
  function selectQueued(id:string){if(currentContext.current!==projectId+"/"+environmentId)return;setSelected({id,kind:"job"});setPage("runs");setVersion(n=>n+1)}
  async function start(){
    if(busy||creating||!project||!environment||!scopeValidated||envPending.current||projectPending.current||(!validBudget&&!pending.current))return;
    if(!pending.current)pending.current={key:newKey(),mode,budget:{...budget},projectId,environmentId};
    const intent=pending.current;setBusy(true);setActionError("");
    try{const j=await api<Job>(token,"/jobs",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({mode:intent.mode,project_id:intent.projectId,environment_id:intent.environmentId,...intent.budget})});pending.current=null;selectQueued(j.id)}
    catch(e){if(isDefinitiveRejection(e))pending.current=null;setActionError(errorText(e))}finally{setBusy(false)}
  }
  const filtered=jobs.filter(j=>(statusFilter==="all"||j.status===statusFilter)&&[j.id,j.mode,j.status,j.job_kind==="api_json"?"JSON contract":j.source_run_id?"replay":"exploration"].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  // A report with a job in the current history window is opened through that job.
  // Keep older or standalone imported reports accessible without inventing a job.
  const jobIds=new Set(jobs.map(j=>j.id));
  const reportOnly=runs.filter(r=>!jobIds.has(r.id));
  const filteredReports=reportOnly.filter(r=>(statusFilter==="all"||statusFilter==="report-only")&&[r.id,r.defective?"defective":"clean","report only","report-only"].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const active=jobs.filter(j=>["queued","running","cancelling"].includes(j.status)).length;
  const titles:Record<Page,string>={overview:"Overview",projects:"Projects",environments:"Environments",runs:"Test runs",new:"New run",explorer:"State explorer",findings:"Findings",library:"Test library",suites:"Test suites",regressions:"Regressions","api-testing":"API testing",reports:"Reports",settings:"Settings"};
  const descriptions:Record<Page,string>={overview:"Project activity and saved exploration results.",projects:"Manage applications and their project-level policies.",environments:"Manage the selected project’s environments and target URLs.",runs:"Explore execution history and investigate results.",new:"Configure an isolated, bounded test execution.",explorer:"Explore logical states and observed transitions across completed reports.",findings:"Review consolidated confirmed findings and their source occurrences.",library:"Save reproducible fixture cases and replay or export them.",suites:"Group saved tests and inspect fixture replay results.",regressions:"Compare labelled fixture suite runs against saved baselines.","api-testing":"Manage synthetic OpenAPI contracts, executions and controlled evidence.",reports:"Review and download persisted execution reports.",settings:"Inspect project policy, default budgets and local operator settings."};
  const navGroups:{label:string;pages:NavPage[]}[]=[{label:"WORKSPACE",pages:["overview","projects","environments","runs"]},{label:"EXPLORATION",pages:["explorer","findings"]},{label:"TEST AUTOMATION",pages:["library","suites","regressions","api-testing"]},{label:"MANAGEMENT",pages:["reports","settings"]}];
  function openReportRun(id:string){
    setSelected({id,kind:jobIds.has(id)?"job":"run"});setQuery("");setStatusFilter("all");setReportView("findings");setPage("runs");
  }
  const budgetFields=<div className="budget-fields">{(["max_actions","max_states","max_requests","seconds"] as const).map((key,i)=><label key={key}>{["Max actions","Max states","Max requests","Max seconds"][i]}<input aria-label={["Max actions","Max states","Max requests","Max seconds"][i]} type="number" min={1} max={budgetDefaults[key]} step={1} value={Number.isFinite(budget[key])?budget[key]:""} disabled={busy||creating||pending.current!==null||projectPending.current!==null} onChange={e=>setBudget(prev=>({...prev,[key]:e.target.valueAsNumber}))}/><small>1–{budgetDefaults[key]}</small></label>)}<button disabled={busy||creating||pending.current!==null||projectPending.current!==null} onClick={()=>setBudget(defaults(effective))}>Reset limits</button></div>;
  const renderScope=(policy:Project|undefined)=><div data-testid="project-scope" className="scope-details">{policy?<><dl><div><dt>Active fixture origin</dt><dd className="mono">{policy.scope.origin}</dd></div><div><dt>Policy</dt><dd>{policy.scope.version}</dd></div><div><dt>Allowed methods</dt><dd>{policy.scope.methods.join(", ")}</dd></div><div><dt>Allowed routes</dt><dd className="mono">{policy.scope.routes.join(" · ")}</dd></div></dl>{policy.scope.write_routes.length>0&&<p className="mono">Authorized stateless POST: {policy.scope.write_routes.join(" · ")}</p>}<p className="muted">External targets disabled. All environments use the same isolated fixture. {environmentId==="all"&&"Select a specific environment to run."}</p></>:<p className="muted">Loading project policy…</p>}</div>;
  const renderCompactScope=(policy:Project|undefined)=><div data-testid="project-scope" className="scope-compact">{policy?<><div className="scope-compact-row"><span className="badge">{policy.scope.version}</span><span className="mono">{policy.scope.origin}</span><span className="muted">{policy.scope.methods.join(", ")} · {plural(policy.scope.routes.length,"route")}</span></div>{policy.scope.write_routes.length>0&&<p className="mono">Authorized stateless POST: {policy.scope.write_routes.join(" · ")}</p>}<p className="muted">External targets disabled. {environmentId==="all"?"Select a specific environment to run.":"Isolated fixture only."}</p></>:<p className="muted">Loading project policy…</p>}</div>;
  const scope=renderScope(effective);
  const configurationLocked=busy||creating||pending.current!==null||projectPending.current!==null||envPending.current!==null;
  const validProjectBudget=Object.entries(projectBudget).every(([key,v])=>Number.isInteger(v)&&v>=1&&v<=budgetDefaults[key as keyof Budget]);
  return <div className="app-layout">
    {menuOpen&&<div className="sidebar-backdrop" aria-hidden="true" onClick={()=>{setMenuOpen(false);menuToggleRef.current?.focus()}}/>}
    <aside id="main-sidebar" className={"sidebar"+(menuOpen?" open":"")}><div className="sidebar-head"><div className="brand"><span className="brand-mark" aria-hidden="true">Q</span><div>QAForge<small>QA WORKSPACE</small></div></div><button ref={closeMenuRef} type="button" className="sidebar-close" aria-label="Close navigation menu" onClick={()=>{setMenuOpen(false);menuToggleRef.current?.focus()}}>✕</button></div><nav aria-label="Main navigation">{navGroups.map(group=><div className="nav-group" key={group.label}><p className="nav-caption">{group.label}</p>{group.pages.map(p=><button key={p} className={p==="environments"?"nav-child":undefined} aria-current={page===p?"page":undefined} onClick={()=>navigate(p)}><NavIcon name={p}/>{titles[p]}</button>)}</div>)}</nav><div className="sidebar-foot"><span className="connection-dot" aria-hidden="true"/><div><strong>Local environment</strong><small>Controlled fixture only</small></div></div></aside>
    <div className="app-main"><header className="topbar"><div className="topbar-start"><button ref={menuToggleRef} type="button" className="menu-toggle" aria-expanded={menuOpen} aria-controls="main-sidebar" aria-label={menuOpen?"Close navigation menu":"Open navigation menu"} onClick={()=>setMenuOpen(v=>!v)}><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg><span>Menu</span></button><div className="scope-switches"><div className="project-switch"><label htmlFor="project">Project</label><select id="project" value={projectId} disabled={busy||creating||pending.current!==null||projectPending.current!==null||envPending.current!==null} onChange={e=>{const p=projects.find(x=>x.id===e.target.value);if(p)switchProject(p)}}>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></div><div className="project-switch"><label htmlFor="environment">Environment</label><select id="environment" value={environmentId} disabled={!project||!environments.length||busy||creating||pending.current!==null||projectPending.current!==null||envPending.current!==null} onChange={e=>switchEnvironment(e.target.value)}>{!environments.length&&<option value={environmentId}>Loading…</option>}{environments.map(e=><option key={e.id} value={e.id}>{e.name}</option>)}<option value="all">All environments</option></select></div></div></div><div className="controls"><span className="local-label">Isolated demo</span><button onClick={logout}>Disconnect</button></div></header>
    <main className="shell"><div className="breadcrumb">Workspace <span>/</span> {project?.name??"Loading project"} <span>/</span> {environmentId==="all"?"All environments":environment?.name??"Loading environment"} <span>/</span> {titles[page]}</div><div className="hero"><div><h1>{titles[page]}</h1><p className="muted">{descriptions[page]}</p></div>{page==="projects"?<button className="primary" disabled={!scopeValidated||configurationLocked||showProjectForm} onClick={()=>{setProjectName("");setNewScope("http-demo-v1");setProjectBudget(defaults(undefined));setProjectError("");setShowProjectForm(true)}}>+ New project</button>:page==="environments"?<button className="primary" disabled={!scopeValidated||!project||configurationLocked||showEnvForm} onClick={()=>{setEnvName("");setEnvScope("inherit");setEnvBudget(defaults(project));setEnvError("");setShowEnvForm(true)}}>+ New environment</button>:page!=="new"&&<button className="primary" disabled={!scopeValidated||!environment} onClick={()=>navigate("new")}>+ New run</button>}</div>
    {error&&<p role="alert" className="error">{error} · Retrying</p>}
    {!scopeValidated?<section className="panel" role="status">Validating workspace scope…</section>:<>
    {page==="overview"&&<><div className="metrics"><div><span>Recent jobs</span><strong>{loaded?jobs.length:"—"}</strong></div><div><span>Active in recent history</span><strong>{loaded?active:"—"}</strong></div><div><span>Saved reports</span><strong>{loaded?runs.length:"—"}</strong></div></div><div className="overview-grid"><section className="panel"><div className="section-head"><div><h2>Recent executions</h2><p className="muted">Counts reflect the API's recent history window, not lifetime totals.</p></div><button onClick={()=>navigate("runs")}>View test runs</button></div>{jobs.slice(0,5).map(j=><button className="run-item" key={j.id} onClick={()=>{setSelected({id:j.id,kind:"job"});navigate("runs")}}><span><b>{j.mode} {j.job_kind==="api_json"?"JSON contract":j.source_run_id?"replay":"exploration"}</b><small>{date(j.created_at)}</small></span><Badge status={j.status}/></button>)}{loaded&&!jobs.length&&<p className="empty">No jobs yet.</p>}</section><div className="overview-side"><section className="panel"><div className="section-head"><div><h2>{environment?"Environment policy":"Project policy"}</h2><p className="muted">Active authorized scope for this workspace.</p></div><button onClick={()=>navigate("settings")}>View policy</button></div>{renderCompactScope(effective)}{effective&&<p className="muted">{plural(effective.max_actions,"action")} · {plural(effective.max_states,"state")} · {plural(effective.max_requests,"request")} · {effective.seconds}s</p>}</section><section className="panel"><h2>Quick actions</h2><p className="muted">Jump directly to active testing and reporting workspaces.</p><div className="controls"><button onClick={()=>navigate("environments")}>Environments &amp; Northstar Lab</button><button onClick={()=>navigate("reports")}>Reports</button><button onClick={()=>navigate("suites")}>Test suites</button><button onClick={()=>navigate("api-testing")}>API testing</button></div></section></div></div></>}
    {page==="projects"&&<div className="config-grid">
      <section className="panel"><h2>Projects</h2><p className="muted">Select an application to manage its configuration.</p>{projects.map(p=><button key={p.id} data-project-id={p.id} className={"run-item "+(projectId===p.id?"selected":"")} disabled={configurationLocked} onClick={()=>switchProject(p)}><span><b>{p.name}</b><small>{p.scope.version} · {plural(p.max_requests,"request")} · {p.seconds}s</small></span></button>)}</section>
      <section className="panel"><h2>Current project</h2><p className="project-title">{project?.name??"Loading…"}</p>{renderScope(project)}<h3>Saved default limits</h3>{project&&<p className="muted">{plural(project.max_actions,"action")} · {plural(project.max_states,"state")} · {plural(project.max_requests,"request")} · {project.seconds}s</p>}<button disabled={!project} onClick={()=>navigate("environments")}>Manage environments</button></section>
      {showProjectForm&&<section className="panel creation-panel"><h2>Create a project</h2><p className="muted">Projects organize applications and their environments. Each new project gets an immutable default synthetic environment.</p><div className="form-stack"><label htmlFor="project-name">New project name</label><input id="project-name" maxLength={80} value={projectName} disabled={creating||projectPending.current!==null} onChange={e=>setProjectName(e.target.value)}/><label htmlFor="project-scope-kind">Project scope</label><select id="project-scope-kind" value={newScope} disabled={creating||projectPending.current!==null} onChange={e=>setNewScope(e.target.value)}><option value="http-demo-v1">Read-only navigation</option><option value="http-demo-form-v1">Navigation + synthetic form tests</option></select><h3>Default execution limits</h3><div className="budget-fields">{(["max_actions","max_states","max_requests","seconds"] as const).map((key,i)=><label key={key}>{["Max actions","Max states","Max requests","Max seconds"][i]}<input aria-label={["Max actions","Max states","Max requests","Max seconds"][i]} type="number" min={1} max={budgetDefaults[key]} step={1} value={Number.isFinite(projectBudget[key])?projectBudget[key]:""} disabled={creating||projectPending.current!==null} onChange={e=>setProjectBudget(prev=>({...prev,[key]:e.target.valueAsNumber}))}/></label>)}</div><button className="primary" disabled={creating||busy||pending.current!==null||envPending.current!==null||(!projectPending.current&&(!validProjectBudget||!projectName.trim()))} onClick={createProject}>{creating?"Creating...":projectPending.current?"Retry project":"Create project"}</button><button disabled={creating||projectPending.current!==null} onClick={()=>{setShowProjectForm(false);setProjectError("")}}>Cancel</button></div>{!validProjectBudget&&<p className="error">Enter whole numbers within the allowed limits.</p>}{projectError&&<p role="alert" className="error">{projectError}</p>}</section>}
    </div>}
    {page==="environments"&&<div className="env-layout">
      {showEnvForm&&<section className="panel creation-panel"><h2>Create an environment</h2><p className="muted">After creating the environment, configure its external Base URL using + Configure URL. Saving a URL does not enable external execution.</p><div className="form-stack"><label htmlFor="env-name">Environment name</label><input id="env-name" maxLength={80} value={envName} disabled={creating||envPending.current!==null} onChange={e=>setEnvName(e.target.value)}/><label htmlFor="env-scope">Environment policy</label><select id="env-scope" value={envScope} disabled={creating||envPending.current!==null} onChange={e=>setEnvScope(e.target.value)}><option value="inherit">Inherit project policy</option><option value="http-demo-v1">Read-only navigation</option>{project?.scope_version==="http-demo-form-v1"&&<option value="http-demo-form-v1">Navigation + synthetic form tests</option>}</select><div className="budget-fields">{(["max_actions","max_states","max_requests","seconds"] as const).map((key,i)=><label key={key}>{["Environment action limit","Environment state limit","Environment request limit","Environment duration limit"][i]}<input type="number" min={1} max={budgetDefaults[key]} step={1} value={Number.isFinite(envBudget[key])?envBudget[key]:""} disabled={creating||envPending.current!==null} onChange={e=>setEnvBudget(prev=>({...prev,[key]:e.target.valueAsNumber}))}/></label>)}</div><div className="form-actions"><button disabled={creating||envPending.current!==null} onClick={()=>setEnvBudget(defaults(project))}>Use project limits</button><button className="primary" disabled={!project||creating||busy||pending.current!==null||projectPending.current!==null||(!envPending.current&&(!validEnvBudget||!envName.trim()))} onClick={createEnvironment}>{creating?"Creating...":envPending.current?"Retry environment":"Create environment"}</button><button disabled={creating||envPending.current!==null} onClick={()=>{setShowEnvForm(false);setEnvError("")}}>Cancel</button></div></div>{envError&&<p role="alert" className="error">{envError}</p>}</section>}
      <div className="env-top-grid">
        <section className="panel env-list-panel"><div className="section-head"><div><h2>Environments</h2><p className="muted">Select an environment in {project?.name??"the current project"}.</p></div><span className="badge">{environments.length}</span></div><div className="env-list">{environments.map(e=><button key={e.id} className={"run-item env-item "+(environmentId===e.id?"selected":"")} disabled={configurationLocked} onClick={()=>switchEnvironment(e.id)}><span><b>{e.name}{e.is_default?" (default)":""}</b><small>{e.scope.version} · {plural(e.max_requests,"request")} · {e.seconds}s</small></span></button>)}</div></section>
        <section className="panel env-selected-panel"><div className="section-head"><div><h2>Selected environment</h2>{environment&&<p className="env-selected-name">{environment.name}</p>}</div>{environment&&<span className="badge">{environment.scope.version}</span>}</div>{environment?<><p className="muted env-lead">Current execution uses the isolated fixture. External URLs are configured separately below.</p><div data-testid="project-scope" className="env-scope-compact"><dl className="env-scope-grid"><div><dt>Active fixture origin</dt><dd className="mono">{environment.scope.origin}</dd></div><div><dt>Allowed methods</dt><dd>{environment.scope.methods.join(", ")}</dd></div><div className="env-scope-wide"><dt>Allowed routes</dt><dd className="mono">{environment.scope.routes.join(" · ")}</dd></div></dl>{environment.scope.write_routes.length>0&&<p className="mono env-write-note">Authorized stateless POST: {environment.scope.write_routes.join(" · ")}</p>}<p className="muted env-policy-note">External targets disabled. All environments use the same isolated fixture.</p></div><div className="env-limits-bar" aria-label="Saved execution limits"><div className="limit-chip"><span>Actions</span><strong>{environment.max_actions}</strong></div><div className="limit-chip"><span>States</span><strong>{environment.max_states}</strong></div><div className="limit-chip"><span>Requests</span><strong>{environment.max_requests}</strong></div><div className="limit-chip"><span>Duration</span><strong>{environment.seconds}s</strong></div></div></>:<p className="muted">Select an individual environment to inspect its configuration.</p>}</section>
      </div>
      {environment&&<TargetConfiguration key={projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} maxRequests={environment.max_requests} newKey={newKey}/>}
      {environment&&<LabRuns key={"lab/"+projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} maxStates={environment.max_states} maxRequests={environment.max_requests} seconds={environment.seconds} newKey={newKey} onOpenReport={openStaticReport}/>}
    </div>}
    {(page==="explorer"||page==="findings")&&<ProjectInsights key={projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} page={page} loaded={loaded} runsSignature={runs.map(r=>r.id).join(",")} environments={environments} onOpen={openReportRun}/>}
    {page==="api-testing"&&<ApiTesting key={projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} newKey={newKey} onOpenJob={selectQueued}/>}
    {page==="regressions"&&<Regressions key={projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} onOpenJob={selectQueued}/>}
    {page==="suites"&&<TestSuites key={projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} newKey={newKey} onOpenJob={selectQueued}/>}
    {page==="library"&&<TestLibrary key={projectId+"/"+environmentId} token={token} projectId={projectId} environmentId={environmentId} newKey={newKey} onQueued={selectQueued}/>}
    {page==="reports"&&<ReportsSection token={token} projectId={projectId} environmentId={environmentId} runs={runs} loaded={loaded} initialId={selected?.id} tab={reportTab} onTabChange={t=>{setReportTab(t);if(t==="fixture")setStaticSessionId("")}} initialSessionId={staticSessionId} onSelectSession={setStaticSessionId} onOpen={openReportRun}/>}
    {page==="settings"&&<div className="config-grid"><section className="panel"><h2>{environment?"Environment policy":"Project policy"}</h2>{scope}<h3>Saved default limits</h3>{effective&&<dl className="settings-limits"><div><dt>Browser actions</dt><dd>{effective.max_actions}</dd></div><div><dt>States</dt><dd>{effective.max_states}</dd></div><div><dt>Requests</dt><dd>{effective.max_requests}</dd></div><div><dt>Duration (seconds)</dt><dd>{effective.seconds}</dd></div></dl>}<p className="muted">Saved scope and defaults are immutable. Configure a separate execution budget for the next run.</p><button disabled={!environment||busy||creating||pending.current!==null||projectPending.current!==null||envPending.current!==null} onClick={()=>{setBudget(defaults(environment));navigate("new")}}>Configure next run</button></section><section className="panel"><h2>Local workspace</h2><dl className="settings-limits"><div><dt>Connection</dt><dd>Local operator session</dd></div><div><dt>Targets</dt><dd>Isolated fixture only</dd></div><div><dt>Credential storage</dt><dd>Memory only</dd></div></dl><p className="muted">Backups and dispatcher maintenance are trusted host operations, not browser actions. Disconnect to clear the current session.</p><button onClick={logout}>Disconnect session</button></section></div>}
    {page==="new"&&<div className="config-grid"><section className="panel"><h2>Execution settings</h2>{!environment&&<p role="status">Select a specific environment before starting a run.</p>}<div className="form-stack"><label htmlFor="mode">Fixture mode</label><select id="mode" value={mode} disabled={busy||pending.current!==null} onChange={e=>setMode(e.target.value as Mode)}><option value="defective">Defective</option><option value="clean">Clean</option></select><p className="muted">Defective seeds known faults; Clean is the negative control.</p><h3>Execution limits</h3>{budgetFields}{!validBudget&&<p className="error">Enter whole numbers within the allowed limits.</p>}{actionError&&<p role="alert" className="error">{actionError}</p>}<div className="controls"><button onClick={()=>navigate("runs")}>Back to runs</button><button className="primary" onClick={start} disabled={busy||creating||!environment||envPending.current!==null||projectPending.current!==null||(!validBudget&&!pending.current)}>{busy?"Submitting...":pending.current?"Retry job":"Start job"}</button></div></div></section><section className="panel"><div className="section-head"><div><h2>Authorized scope</h2><p className="muted">Execution is restricted to this isolated fixture policy.</p></div><button onClick={()=>navigate("settings")}>Full policy</button></div>{renderCompactScope(effective)}</section></div>}
    {page==="runs"&&<div className="workspace"><aside className="history"><section className="panel"><div className="section-head"><h2>Jobs</h2><small>{jobs.length}</small></div><label className="filter-label">Search jobs<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="ID, mode or status"/></label><label className="filter-label">Status<select aria-label="Status" value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option value="all">All statuses</option>{["queued","running","cancelling","completed","cancelled","failed"].map(s=><option key={s}>{s}</option>)}{reportOnly.length>0&&<option value="report-only">Report only</option>}</select></label><div className="history-list" data-testid="job-history">{!loaded?<p role="status">Loading...</p>:!jobs.length&&!reportOnly.length?<p className="empty">No jobs yet.</p>:!filtered.length&&!filteredReports.length&&<p className="empty">No matching jobs.</p>}{filtered.map(j=><button className={"run-item "+(selected?.id===j.id&&selected.kind==="job"?"selected":"")} data-job-id={j.id} key={j.id} onClick={()=>setSelected({id:j.id,kind:"job"})}><span><b>{j.mode} {j.job_kind==="api_json"?"JSON contract":j.source_run_id?"replay":"exploration"}</b><small>{short(j.id)} · {date(j.created_at)}{environmentId==="all"&&" · "+(environments.find(e=>e.id===j.environment_id)?.name??"Environment")}</small></span><Badge status={j.status}/></button>)}{filteredReports.map(r=><button className={"run-item "+(selected?.id===r.id&&selected.kind==="run"?"selected":"")} data-report-id={r.id} key={r.id} onClick={()=>{setSelected({id:r.id,kind:"run"});setReportView("findings")}}><span><b>{r.defective?"Defective":"Clean"} report</b><small>{short(r.id)} · {r.state_count} states · {r.finding_count+r.form_finding_count} findings{environmentId==="all"&&" · "+(environments.find(e=>e.id===r.environment_id)?.name??"Environment")}</small></span><Badge status="report only"/></button>)}</div>{loaded&&reportOnly.length>0&&<small className="muted">Report-only entries have no matching job in recent history.</small>}</section></aside>
    <div className="detail">{selected?selected.kind==="job"?<JobDetail key={selected.id} token={token} id={selected.id} refresh={()=>setVersion(n=>n+1)} onQueued={selectQueued}/>:<><section className="panel"><h2>Report details</h2><p className="muted">No matching job in the recent history window.</p><p className="mono muted">{selected.id}</p></section><nav className="detail-tabs" aria-label="Report details"><button aria-pressed={reportView==="findings"} onClick={()=>setReportView("findings")}>Findings &amp; tests</button><button aria-pressed={reportView==="graph"} onClick={()=>setReportView("graph")}>State explorer</button></nav><Results key={selected.id} token={token} id={selected.id} onQueued={selectQueued} view={reportView}/></>:<section className="panel empty"><h2>No execution selected</h2><p>Choose an existing job or create a new run.</p><button className="primary" disabled={!environment} onClick={()=>setPage("new")}>Create a run</button></section>}</div></div>}
    </>}
    </main></div></div>
}
function App(){const [token,setToken]=useState("");return token?<Dashboard token={token} logout={()=>setToken("")}/>:<Login connect={setToken}/>}
createRoot(document.getElementById("root")!).render(<App/>);
