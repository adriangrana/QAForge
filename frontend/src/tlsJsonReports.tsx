import { useEffect, useState } from "react";
import { errorText, HttpStatusBadge, toApiError } from "./ui";
type Report={session_id:string;project_id:string;environment_id:string;target_id:string;origin:string;source_kind:string;launch_manifest_sha256:string;report_sha256:string;imported_at:string;report:{session_id:string;launch_manifest_sha256:string;contract_sha256:string;schema:string;source_kind:string;all_matched:boolean;complete:boolean;counts:Record<string,number>;items:{path:string;method:string;observed_status:number;outcome:string}[]}};
export function TlsJsonReports({token,projectId,environmentId}:{token:string;projectId:string;environmentId:string}){
  const [items,setItems]=useState<Report[]>([]),[selected,setSelected]=useState(""),[loaded,setLoaded]=useState(false),[error,setError]=useState(""),[revision,setRevision]=useState(0);
  const root="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/tls-json-reports";
  useEffect(()=>{
    const controller=new AbortController();setItems([]);setSelected("");setLoaded(false);setError("");
    fetch(root,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json()})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||!Array.isArray(d.items)||d.items.some((i:Report)=>i.project_id!==projectId||i.environment_id!==environmentId||i.source_kind!=="controlled_tls_fixture"||i.report.schema!=="controlled-json-batch-v1"||i.report.source_kind!==i.source_kind||i.report.session_id!==i.session_id||i.report.launch_manifest_sha256!==i.launch_manifest_sha256||!i.report.complete))throw new Error("Unexpected TLS evidence identity");setItems(d.items);setLoaded(true)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"TLS JSON evidence unavailable."))});
    return()=>controller.abort();
  },[root,token,projectId,environmentId,revision]);
  const item=items.find(i=>i.session_id===selected);
  return <section className="panel" data-testid="tls-json-reports"><div className="section-head"><h2>Controlled TLS JSON evidence</h2><button onClick={()=>setRevision(r=>r+1)}>Refresh TLS evidence</button></div>
    <p className="muted">Read-only reports from completed isolated TLS fixtures. No live execution, raw response bodies or external API authorization.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    {loaded&&!items.length?<p>No saved TLS JSON reports.</p>:<label className="field-stack">TLS JSON report<select aria-label="TLS JSON report" value={selected} disabled={!loaded} onChange={e=>setSelected(e.target.value)}><option value="">Choose saved TLS report</option>{items.map(i=><option key={i.session_id} value={i.session_id}>{i.origin} · {i.session_id.slice(0,8)}</option>)}</select></label>}
    {item&&<div data-testid="tls-json-result"><h3>{item.report.all_matched?"All assertions matched":"Completed with contract mismatches"}</h3>
      <p>{item.report.items.length} observed GETs · <strong data-testid="tls-json-matched">{item.report.counts.matched??0}</strong> matched · <strong data-testid="tls-json-mismatches">{item.report.items.length-(item.report.counts.matched??0)}</strong> mismatches</p>
      <div className="table-scroll"><table aria-label="TLS JSON assertions"><thead><tr><th>Path</th><th>HTTP</th><th>Assertion</th></tr></thead><tbody>{item.report.items.map(i=><tr key={i.path}><td className="mono">{i.method} {i.path}</td><td><HttpStatusBadge status={i.observed_status}/></td><td>{i.outcome}</td></tr>)}</tbody></table></div>
      <p className="muted">Manifest SHA-256: <span className="mono">{item.launch_manifest_sha256.slice(0,16)}…</span> · Contract SHA-256: <span className="mono">{item.report.contract_sha256.slice(0,16)}…</span> · Report SHA-256: <span className="mono">{item.report_sha256.slice(0,16)}…</span></p>
    </div>}
  </section>;
}
