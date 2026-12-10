import { useEffect, useRef, useState } from "react";
import { ApiJsonJobs } from "./apiJsonJobs";
import { TlsJsonReports } from "./tlsJsonReports";
import { errorText, HttpStatusBadge, toApiError } from "./ui";
type Summary={session_id:string;target_id:string;project_id:string;environment_id:string;origin:string;source_kind:string;report_sha256:string;imported_at:string};
type Result={schema:string;classification:string;source_kind:string;execution_enabled:boolean;persisted:boolean;project_id:string;environment_id:string;session_id:string;target_id:string;origin:string;report_sha256:string;contract_sha256:string;launch_manifest_sha256:string;counts:Record<string,number>;items:{path:string;method:string;declared_statuses:number[];observed_status:number|null;outcome:string;evidence_state:string}[];skipped:Record<string,number>;all_eligible_observed:boolean};
const names:Record<string,string>={declared:"Declared status",undeclared:"Undeclared status",unverified:"Not verified"};
export function ApiTesting({token,projectId,environmentId,newKey,onOpenJob}:{token:string;projectId:string;environmentId:string;newKey:()=>string;onOpenJob:(id:string)=>void}){
  const [reports,setReports]=useState<Summary[]>([]),[loaded,setLoaded]=useState(false),[selected,setSelected]=useState(""),[raw,setRaw]=useState("");
  const [result,setResult]=useState<Result|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0);
  const pending=useRef<AbortController|null>(null);
  const root="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/static-reports";
  useEffect(()=>()=>pending.current?.abort(),[root,token]);
  useEffect(()=>{
    const controller=new AbortController();setLoaded(false);setReports([]);setSelected("");setResult(null);setError("");
    if(environmentId==="all")return()=>controller.abort();
    fetch(root+"?limit=50",{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json()})
      .then(d=>{if(controller.signal.aborted)return;if(!Array.isArray(d.items)||d.items.some((s:Summary)=>s.project_id!==projectId||s.environment_id!==environmentId||s.source_kind!=="controlled_fixture"))throw new Error("Unexpected observation scope");setReports(d.items);setLoaded(true)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"Observation list unavailable."))});
    return()=>controller.abort();
  },[root,token,environmentId,projectId,revision]);
  const report=reports.find(r=>r.session_id===selected);
  const size=new TextEncoder().encode(raw).length;
  async function check(){
    if(pending.current||!report||size<1||size>262144)return;
    const controller=new AbortController();pending.current=controller;setBusy(true);setResult(null);setError("");
    try{
      const response=await fetch(root+"/"+encodeURIComponent(report.session_id)+"/status-contract",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:raw,cache:"no-store",signal:controller.signal});
      if(!response.ok)throw await toApiError(response);
      const data:Result=await response.json();
      if(data.project_id!==projectId||data.environment_id!==environmentId||data.session_id!==report.session_id||data.target_id!==report.target_id||data.origin!==report.origin||data.report_sha256!==report.report_sha256||data.schema!=="openapi-observed-status-v1"||data.classification!=="status_assertions_only"||data.source_kind!=="controlled_fixture"||data.execution_enabled!==false||data.persisted!==false)throw new Error("Unexpected assertion identity");
      if(!controller.signal.aborted)setResult(data);
    }catch(e){if(!controller.signal.aborted)setError(errorText(e,"Status contract unavailable."))}
    finally{if(pending.current===controller){pending.current=null;if(!controller.signal.aborted)setBusy(false)}}
  }
  if(environmentId==="all")return <section className="panel empty"><h2>Select a specific environment</h2><p>API evidence is environment scoped.</p></section>;
  return <div className="api-workspace" data-testid="api-testing"><ApiJsonJobs token={token} projectId={projectId} environmentId={environmentId} newKey={newKey} onOpenJob={onOpenJob}/><TlsJsonReports token={token} projectId={projectId} environmentId={environmentId}/><section className="panel"><div className="section-head"><h2>Observed HTTP status contracts</h2><button disabled={busy} onClick={()=>setRevision(r=>r+1)}>Refresh evidence</button></div>
    <p className="muted">Check exact OpenAPI GET status declarations against saved controlled HTML observations. No live requests, JSON schema validation or contract persistence. A declared error status is not a healthy response.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    {loaded&&!reports.length?<p>No saved observation reports.</p>:<label className="field-stack">Source observation<select aria-label="Source observation" value={selected} disabled={busy||!loaded} onChange={e=>{setSelected(e.target.value);setResult(null);setError("")}}><option value="">Choose a saved observation</option>{reports.map(r=><option key={r.session_id} value={r.session_id}>{r.origin} · {r.session_id.slice(0,8)}</option>)}</select></label>}
    {report&&<form className="form-stack" onSubmit={e=>{e.preventDefault();void check()}}><label>OpenAPI JSON<textarea className="code-editor" aria-label="OpenAPI JSON" rows={10} value={raw} disabled={busy} maxLength={262144} onChange={e=>{setRaw(e.target.value);setResult(null);setError("")}}/></label><small>{size} / 262144 bytes</small><button className="primary" disabled={busy||size===0||size>262144}>Check observed statuses</button></form>}
  </section>{result&&<section className="panel" data-testid="status-contract-result"><h2>Status assertion results</h2>
    <p>{result.items.length} eligible GET operations · {Object.values(result.skipped).reduce((a,b)=>a+b,0)} skipped entries</p>
    <p>{result.all_eligible_observed?"Every eligible operation has a saved status.":"Some or all eligible operations lack evidence."} No full API conformance claim.</p>
    <div className="metrics"><div><span>Declared</span><strong data-testid="contract-declared">{result.counts.declared}</strong></div><div><span>Undeclared</span><strong data-testid="contract-undeclared">{result.counts.undeclared}</strong></div><div><span>Not verified</span><strong data-testid="contract-unverified">{result.counts.unverified}</strong></div></div>
    <div className="table-scroll"><table aria-label="HTTP status assertions"><thead><tr><th>Path</th><th>Declared statuses</th><th>Observed</th><th>Assertion</th></tr></thead><tbody>{result.items.map(item=><tr key={item.path}><td className="mono">{item.method} {item.path}</td><td>{item.declared_statuses.join(", ")}</td><td><HttpStatusBadge status={item.observed_status} observationOnly/></td><td>{names[item.outcome]}</td></tr>)}</tbody></table></div>
    <p className="muted">Evidence SHA-256: <span className="mono">{result.report_sha256.slice(0,16)}…</span> · Contract SHA-256: <span className="mono">{result.contract_sha256.slice(0,16)}…</span></p>
  </section>}</div>;
}
