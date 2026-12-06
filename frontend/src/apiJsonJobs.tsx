import { useEffect, useRef, useState } from "react";
type Mode="clean"|"defective";
export type ApiJsonResult={schema:string;source_kind:string;contract_sha256:string;mode:Mode;complete:boolean;all_matched:boolean;counts:Record<string,number>;items:{path:string;method:string;observed_status:number;outcome:string}[]};
type Job={id:string;project_id:string;environment_id:string;job_kind:string;mode:Mode;status:string;api_contract_sha256:string;api_result:ApiJsonResult|null;api_result_sha256:string|null;failure_code:string|null};
export function ApiJsonOutcome({result,digest}:{result:ApiJsonResult;digest:string|null}){
  return <section className="panel" data-testid="api-json-result"><h3>JSON contract results</h3>
    <p>{result.all_matched?"All fixed contract assertions matched.":"Completed with contract mismatches."} Synthetic fixture only.</p>
    <div className="metrics"><div><span>Matched</span><strong data-testid="json-matched">{result.counts.matched??0}</strong></div><div><span>Mismatches</span><strong data-testid="json-mismatches">{result.items.length-(result.counts.matched??0)}</strong></div></div>
    <div className="table-scroll"><table aria-label="JSON contract results"><thead><tr><th>Path</th><th>HTTP</th><th>Assertion</th></tr></thead><tbody>{result.items.map(i=><tr key={i.path}><td className="mono">{i.method} {i.path}</td><td>{i.observed_status}</td><td>{i.outcome}</td></tr>)}</tbody></table></div>
    <p className="muted">Contract SHA-256: <span className="mono">{result.contract_sha256.slice(0,16)}…</span>{digest&&<> · Result SHA-256: <span className="mono">{digest.slice(0,16)}…</span></>}</p>
  </section>;
}
export function ApiJsonJobs({token,projectId,environmentId,newKey,onOpenJob}:{token:string;projectId:string;environmentId:string;newKey:()=>string;onOpenJob:(id:string)=>void}){
  const [mode,setMode]=useState<Mode>("clean"),[jobs,setJobs]=useState<Job[]>([]),[loaded,setLoaded]=useState(false),[error,setError]=useState(""),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0);
  const [pending,setPending]=useState<{key:string;mode:Mode}|null>(null);
  const mutation=useRef<AbortController|null>(null);
  const root="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/api-json-jobs";
  useEffect(()=>()=>mutation.current?.abort(),[root,token]);
  useEffect(()=>{
    const controller=new AbortController();
    fetch(root,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw new Error("JSON jobs: HTTP "+r.status);return r.json()})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||!Array.isArray(d.items)||d.items.some((j:Job)=>j.project_id!==projectId||j.environment_id!==environmentId||j.job_kind!=="api_json"))throw new Error("Unexpected API job scope");setJobs(d.items);setLoaded(true)})
      .catch(e=>{if(!controller.signal.aborted)setError(String(e.message??e))});
    return()=>controller.abort();
  },[root,token,projectId,environmentId,revision]);
  async function launch(){
    if(mutation.current)return;
    const intent=pending??{key:newKey(),mode};
    const controller=new AbortController();mutation.current=controller;setPending(intent);setBusy(true);setError("");
    try{
      const response=await fetch(root,{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({mode:intent.mode}),cache:"no-store",signal:controller.signal});
      if(!response.ok){if(!controller.signal.aborted&&response.status>=400&&response.status<500)setPending(null);throw new Error("Queue API job: HTTP "+response.status)}
      const job:Job=await response.json();
      if(job.job_kind!=="api_json"||job.project_id!==projectId||job.environment_id!==environmentId||job.mode!==intent.mode)throw new Error("Unexpected queued job identity");
      if(!controller.signal.aborted){setPending(null);setRevision(r=>r+1)}
    }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:"API job unavailable")}
    finally{if(mutation.current===controller){mutation.current=null;if(!controller.signal.aborted)setBusy(false)}}
  }
  return <div data-testid="api-json-jobs"><section className="panel"><div className="section-head"><h2>Run synthetic JSON contract</h2><button disabled={busy} onClick={()=>setRevision(r=>r+1)}>Refresh API jobs</button></div>
    <p className="muted">Versioned fixture-json-v1 · three fixed loopback GETs · 5-second execution budget. No external API or arbitrary input. The local host dispatcher must be running.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    <label>JSON fixture mode<select aria-label="JSON fixture mode" value={mode} disabled={busy||pending!==null} onChange={e=>setMode(e.target.value as Mode)}><option value="clean">Clean</option><option value="defective">Defective</option></select></label>
    <button className="primary" disabled={busy||!loaded} onClick={()=>void launch()}>{pending?"Retry same API job":"Queue JSON contract"}</button>
    <h3>Recent API jobs</h3>{loaded&&!jobs.length&&<p>No JSON jobs yet.</p>}
    {jobs.map(j=><article className="finding" key={j.id} data-json-job={j.id}><h3>{j.mode} · {j.status}</h3><p className="mono muted">{j.id}</p>{j.failure_code&&<p className="error">{j.failure_code}</p>}{j.api_result&&<p>{j.api_result.counts.matched??0} / {j.api_result.items.length} assertions matched</p>}<button onClick={()=>onOpenJob(j.id)}>Open API job</button></article>)}
  </section></div>;
}
