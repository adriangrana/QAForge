import { useEffect, useRef, useState } from "react";
import { errorText, HttpStatusBadge, isDefinitiveRejection, toApiError } from "./ui";
type Mode="clean"|"defective";
export type ApiJsonResult={schema:string;source_kind:string;contract_sha256:string;mode:Mode;complete:boolean;all_matched:boolean;counts:Record<string,number>;items:{path:string;method:string;observed_status:number;outcome:string}[]};
type Contract={id:string;project_id:string;environment_id:string;name:string;contract_sha256:string;operation_count:number};
type Job={api_saved_contract_id:string|null;id:string;project_id:string;environment_id:string;job_kind:string;mode:Mode;status:string;api_contract_sha256:string;api_result:ApiJsonResult|null;api_result_sha256:string|null;failure_code:string|null};
export function ApiJsonOutcome({result,digest}:{result:ApiJsonResult;digest:string|null}){
  return <section className="panel" data-testid="api-json-result"><h3>JSON contract results</h3>
    <p>{result.all_matched?"All contract assertions matched.":"Completed with contract mismatches."} Synthetic fixture only.</p>
    <div className="metrics"><div><span>Matched</span><strong data-testid="json-matched">{result.counts.matched??0}</strong></div><div><span>Mismatches</span><strong data-testid="json-mismatches">{result.items.length-(result.counts.matched??0)}</strong></div></div>
    <div className="table-scroll"><table aria-label="JSON contract results"><thead><tr><th>Path</th><th>HTTP</th><th>Assertion</th></tr></thead><tbody>{result.items.map(i=><tr key={i.path}><td className="mono">{i.method} {i.path}</td><td><HttpStatusBadge status={i.observed_status}/></td><td>{i.outcome}</td></tr>)}</tbody></table></div>
    <p className="muted">Contract SHA-256: <span className="mono">{result.contract_sha256.slice(0,16)}…</span>{digest&&<> · Result SHA-256: <span className="mono">{digest.slice(0,16)}…</span></>}</p>
  </section>;
}
export function ApiJsonJobs({token,projectId,environmentId,newKey,onOpenJob}:{token:string;projectId:string;environmentId:string;newKey:()=>string;onOpenJob:(id:string)=>void}){
  const [mode,setMode]=useState<Mode>("clean"),[jobs,setJobs]=useState<Job[]>([]),[loaded,setLoaded]=useState(false),[error,setError]=useState(""),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0);
  const [pending,setPending]=useState<{key:string;mode:Mode;contractId:string;digest:string|null}|null>(null);
  const [contracts,setContracts]=useState<Contract[]>([]),[contractId,setContractId]=useState(""),[name,setName]=useState(""),[raw,setRaw]=useState(""),[contractsLoaded,setContractsLoaded]=useState(false);
  const [creating,setCreating]=useState(false);
  const size=new TextEncoder().encode(raw).length;
  const contractRoot="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/api-json-contracts";
  const mutation=useRef<AbortController|null>(null);
  const root="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/api-json-jobs";
  useEffect(()=>()=>mutation.current?.abort(),[root,token]);
  useEffect(()=>{
    const controller=new AbortController();
    fetch(root,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json()})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||!Array.isArray(d.items)||d.items.some((j:Job)=>j.project_id!==projectId||j.environment_id!==environmentId||j.job_kind!=="api_json"))throw new Error("Unexpected API job scope");setJobs(d.items);setLoaded(true)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"API jobs unavailable."))});
    return()=>controller.abort();
  },[root,token,projectId,environmentId,revision]);
  useEffect(()=>{
    const controller=new AbortController();
    fetch(contractRoot,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json()})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||!Array.isArray(d.items)||d.items.some((i:Contract)=>i.project_id!==projectId||i.environment_id!==environmentId))throw new Error("Unexpected contract scope");setContracts(d.items);setContractsLoaded(true)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"Saved contracts unavailable."))});
    return()=>controller.abort();
  },[contractRoot,token,projectId,environmentId,revision]);
  function example(){
    const schema={type:"object",properties:{ready:{type:"boolean",const:true}},required:["ready"],additionalProperties:false};
    const response={content:{"application/json":{schema}}};
    setRaw(JSON.stringify({openapi:"3.1.0",servers:[{url:"http://qaforge-api.invalid"}],paths:{"/api/health":{get:{responses:{"200":response}}}}},null,2));
  }
  async function save(){
    if(mutation.current||pending||!name.trim()||!raw||new TextEncoder().encode(raw).length>16384)return;
    const controller=new AbortController();mutation.current=controller;setBusy(true);setError("");
    try{
      const response=await fetch(contractRoot+"?name="+encodeURIComponent(name),{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:raw,cache:"no-store",signal:controller.signal});
      if(!response.ok)throw await toApiError(response);
      const item:Contract=await response.json();
      if(item.project_id!==projectId||item.environment_id!==environmentId||item.name!==name||!/^[a-f0-9]{64}$/.test(item.contract_sha256))throw new Error("Unexpected saved contract identity");
      if(!controller.signal.aborted){setContracts(prev=>[item,...prev.filter(i=>i.id!==item.id)]);setContractId(item.id);setName("");setRaw("");setCreating(false);setRevision(r=>r+1)}
    }catch(e){if(!controller.signal.aborted)setError(errorText(e,"Save failed."))}
    finally{if(mutation.current===controller){mutation.current=null;if(!controller.signal.aborted)setBusy(false)}}
  }
  async function launch(){
    if(mutation.current)return;
    const selected=contracts.find(i=>i.id===contractId);
    if(contractId&&!selected)return;
    const intent=pending??{key:newKey(),mode,contractId,digest:selected?.contract_sha256??null};
    const controller=new AbortController();mutation.current=controller;setPending(intent);setBusy(true);setError("");
    try{
      const response=await fetch(root,{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({mode:intent.mode,...(intent.contractId?{contract_id:intent.contractId}:{})}),cache:"no-store",signal:controller.signal});
      if(!response.ok){const err=await toApiError(response);if(!controller.signal.aborted&&isDefinitiveRejection(err))setPending(null);throw err}
      const job:Job=await response.json();
      if(job.job_kind!=="api_json"||job.project_id!==projectId||job.environment_id!==environmentId||job.mode!==intent.mode||job.api_saved_contract_id!==(intent.contractId||null)||(intent.digest!==null&&job.api_contract_sha256!==intent.digest))throw new Error("Unexpected queued job identity");
      if(!controller.signal.aborted){setPending(null);setRevision(r=>r+1)}
    }catch(e){if(!controller.signal.aborted)setError(errorText(e,"API job unavailable."))}
    finally{if(mutation.current===controller){mutation.current=null;if(!controller.signal.aborted)setBusy(false)}}
  }
  const contractName=(j:Job)=>j.api_saved_contract_id?(contracts.find(i=>i.id===j.api_saved_contract_id)?.name??"Saved contract"):"Built-in fixture-json-v1";
  return <div className="api-workspace" data-testid="api-json-jobs">
    <section className="panel" aria-labelledby="api-contract-heading">
      <div className="section-head"><h2 id="api-contract-heading">Saved contracts</h2><button className="primary" aria-expanded={creating} aria-controls="api-contract-editor" disabled={busy||pending!==null} onClick={()=>{setCreating(v=>!v);setName("");setRaw("");setError("")}}>{creating?"Close editor":"+ New contract"}</button></div>
      <p className="muted">Reusable, immutable synthetic OpenAPI 3.1.0 contracts for this environment. New content requires a new name. No credentials or customer data.</p>
      {error&&<p role="alert" className="error">{error}</p>}
      {creating&&<form id="api-contract-editor" className="form-stack api-editor" onSubmit={e=>{e.preventDefault();void save()}}>
        <h3>Create contract</h3>
        <label>Contract name<input aria-label="Contract name" value={name} maxLength={80} disabled={busy||pending!==null} onChange={e=>setName(e.target.value)}/></label>
        <label>Synthetic OpenAPI JSON<textarea className="code-editor" aria-label="Synthetic OpenAPI JSON" rows={12} value={raw} disabled={busy||pending!==null} onChange={e=>setRaw(e.target.value)}/></label>
        <small aria-live="polite" className={size>16384?"error":"muted"}>{size} / 16384 bytes · Descriptions and info are discarded.</small>
        <div className="form-actions"><button type="button" disabled={busy||pending!==null} onClick={example}>Use health example</button><button type="button" disabled={busy} onClick={()=>{setCreating(false);setName("");setRaw("");setError("")}}>Cancel</button><button type="submit" className="primary" disabled={busy||pending!==null||!contractsLoaded||!name.trim()||!raw||size>16384}>Save API contract</button></div>
      </form>}
      <div className="table-scroll"><table aria-label="Saved API contracts"><thead><tr><th>Contract</th><th>Operations</th><th>Source</th></tr></thead><tbody>
        <tr><td>fixture-json-v1</td><td>3 GETs</td><td>Built-in</td></tr>
        {contracts.map(i=><tr key={i.id}><td>{i.name}</td><td>{i.operation_count} GETs</td><td>Saved</td></tr>)}
      </tbody></table></div>
      {!contractsLoaded&&!error&&<p role="status" className="muted">Loading saved contracts…</p>}
    </section>
    <section className="panel" aria-labelledby="api-run-heading">
      <div className="section-head"><h2 id="api-run-heading">Run synthetic JSON contract</h2></div>
      <p className="muted">Fixed synthetic service · up to three loopback GETs · 5-second execution budget. No external API. The local host dispatcher must be running.</p>
      <form className="form-stack" onSubmit={e=>{e.preventDefault();void launch()}}>
        <div className="budget-fields">
          <label>API contract<select aria-label="API contract" value={contractId} disabled={busy||pending!==null||!contractsLoaded} onChange={e=>setContractId(e.target.value)}><option value="">Built-in fixture-json-v1</option>{contracts.map(i=><option key={i.id} value={i.id}>{i.name} · {i.operation_count} GETs</option>)}</select></label>
          <label>JSON fixture mode<select aria-label="JSON fixture mode" value={mode} disabled={busy||pending!==null} onChange={e=>setMode(e.target.value as Mode)}><option value="clean">Clean</option><option value="defective">Defective</option></select></label>
        </div>
        <button type="submit" className="primary" disabled={busy||!loaded||!contractsLoaded}>{pending?"Retry same API job":"Queue JSON contract"}</button>
      </form>
    </section>
    <section className="panel" aria-labelledby="api-jobs-heading">
      <div className="section-head"><h2 id="api-jobs-heading">Recent API jobs</h2><button disabled={busy} onClick={()=>setRevision(r=>r+1)}>Refresh API jobs</button></div>
      {!loaded&&!error&&<p role="status" className="muted">Loading API jobs…</p>}
      {loaded&&!jobs.length&&<div className="empty api-empty"><p>No JSON jobs yet.</p><small>Queue a synthetic contract to see execution results here.</small></div>}
      {!!jobs.length&&<div className="table-scroll"><table aria-label="Recent API jobs"><thead><tr><th>Contract / Job</th><th>Mode</th><th>Status</th><th>Assertions</th><th>Action</th></tr></thead><tbody>
        {jobs.map(j=><tr key={j.id} data-json-job={j.id}><td>{contractName(j)}<div className="mono muted">{j.id.slice(0,8)}</div></td><td>{j.mode}</td><td>{j.status}{j.failure_code&&<div className="error">{j.failure_code}</div>}</td><td>{j.api_result?(j.api_result.counts.matched??0)+" / "+j.api_result.items.length+" matched":"—"}</td><td><button onClick={()=>onOpenJob(j.id)}>Open API job</button></td></tr>)}
      </tbody></table></div>}
    </section>
  </div>;
}
