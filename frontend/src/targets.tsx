import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { errorText, isDefinitiveRejection, toApiError } from "./ui";

type Target = {
  id:string; origin:string; paths:string[]; max_requests:number; validity_hours:number;
  policy_sha256:string; status:"draft"|"approved"|"expired"|"revoked"|"not_yet_valid";
  expires_at:string|null; execution_enabled:false;
};
type Props = {token:string; projectId:string; environmentId:string; maxRequests:number; newKey:()=>string};


type ContractPreview = {schema:"openapi-get-preview-v1";origin:string;target_id:string;policy_sha256:string;
  execution_enabled:false;persisted:false;eligible:{path:string;method:"GET";declared_statuses:number[]}[];
  skipped:{outside_scope:number;non_get:number;unsupported_operation:number;authentication_or_parameters:number;unsupported_responses:number}};
function OpenApiPreview({token,base,target}:{token:string;base:string;target:Target}){
  const [raw,setRaw]=useState(""),[result,setResult]=useState<ContractPreview|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const pending=useRef<AbortController|null>(null);
  useEffect(()=>()=>pending.current?.abort(),[base,token,target.id]);
  async function submit(event:FormEvent){
    event.preventDefault();if(pending.current||!raw.trim())return;
    if(new TextEncoder().encode(raw).length>262144){setError("Contract exceeds 256 KiB.");return;}
    const controller=new AbortController();pending.current=controller;setBusy(true);setError("");setResult(null);
    try{
      const response=await fetch(base+"/"+encodeURIComponent(target.id)+"/openapi-preview",{method:"POST",
        headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:raw,cache:"no-store",signal:controller.signal});
      if(!response.ok)throw await toApiError(response);
      const data:ContractPreview=await response.json();
      if(data.schema!=="openapi-get-preview-v1"||data.target_id!==target.id||data.policy_sha256!==target.policy_sha256||
         data.origin!==target.origin||data.execution_enabled!==false||data.persisted!==false)throw new Error("Unexpected preview identity");
      if(!controller.signal.aborted)setResult(data);
    }catch(err){if(!controller.signal.aborted)setError(errorText(err,"Contract preview unavailable."))}
    finally{if(pending.current===controller){pending.current=null;if(!controller.signal.aborted)setBusy(false);}}
  }
  return <form className="form-stack" onSubmit={submit} data-testid="openapi-preview">
    <p className="muted">OpenAPI 3.0/3.1 JSON, up to 256 KiB. Only exact configured GET routes without credentials or parameters are eligible for preview. Nothing is saved or executed; do not paste secrets.</p>
    <label>OpenAPI JSON<textarea rows={5} maxLength={262144} value={raw} disabled={busy} onChange={event=>{setRaw(event.target.value);setResult(null);setError("");}}/></label>
    <button type="submit" disabled={busy||!raw.trim()}>{busy?"Analyzing…":"Preview contract"}</button>
    {error&&<p role="alert" className="error">{error}</p>}
    {result&&<div data-testid="openapi-result">
      <p className="notice">Preview only · {result.eligible.length} eligible GET operations. No network requests.</p>
      <div className="table-scroll"><table aria-label="Contract GET operations"><thead><tr><th>Method</th><th>Path</th><th>Declared HTTP statuses</th></tr></thead><tbody>
        {result.eligible.map(operation=><tr key={operation.path}><td>GET</td><td className="mono">{operation.path}</td><td>{operation.declared_statuses.join(", ")}</td></tr>)}
        {!result.eligible.length&&<tr><td colSpan={3}>No compatible exact GET operations.</td></tr>}
      </tbody></table></div>
      <p className="muted">Excluded: outside scope {result.skipped.outside_scope} · non-GET {result.skipped.non_get} · unsupported operation {result.skipped.unsupported_operation} · authentication/parameters {result.skipped.authentication_or_parameters} · unsupported responses {result.skipped.unsupported_responses}.</p>
    </div>}
  </form>;
}

export function TargetConfiguration({token,projectId,environmentId,maxRequests,newKey}:Props) {
  const base="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/targets";
  const [items,setItems]=useState<Target[]>([]),[loaded,setLoaded]=useState(false),[error,setError]=useState("");
  const [origin,setOrigin]=useState(""),[paths,setPaths]=useState("/"),[budget,setBudget]=useState(Math.min(20,maxRequests)),[hours,setHours]=useState(24);
  const [busy,setBusy]=useState(false),[confirmed,setConfirmed]=useState<string|null>(null),[showForm,setShowForm]=useState(false);
  const [previewTarget,setPreviewTarget]=useState<string|null>(null);
  const active=useRef(false),lock=useRef(false),refreshSequence=useRef(0),pending=useRef<{key:string;body:string}|null>(null);
  async function request<T>(suffix:string,options:RequestInit={}):Promise<T>{
    const headers=new Headers(options.headers);headers.set("Authorization","Bearer "+token);
    const response=await fetch(base+suffix,{...options,headers,cache:"no-store"});
    if(!response.ok)throw await toApiError(response);
    return response.json() as Promise<T>;
  }
  async function refresh(){
    const sequence=++refreshSequence.current;
    const result=await request<{items:Target[];execution_enabled:false}>("");
    if(active.current&&sequence===refreshSequence.current){setItems(result.items);setLoaded(true);}
  }
  useEffect(()=>{
    active.current=true;
    refresh().catch(()=>{if(active.current)setError("Target configurations unavailable. Retry.");});
    const timer=setInterval(()=>{if(!lock.current)refresh().catch(()=>{});},15000);
    return()=>{active.current=false;refreshSequence.current++;clearInterval(timer);};
  },[base,token]);
  async function perform(action:()=>Promise<void>){
    if(lock.current)return;
    lock.current=true;refreshSequence.current++;setBusy(true);setError("");
    try{await action();await refresh();}
    catch(e){
      if(isDefinitiveRejection(e))pending.current=null;
      if(active.current)setError(errorText(e,"Request failed. Retry."));
    }
    finally{lock.current=false;if(active.current)setBusy(false);}
  }
  function edit(){if(pending.current===null)return;}
  const routes=paths.split("\n").map(p=>p.trim()).filter(Boolean);
  const valid=origin.startsWith("https://")&&routes.length>=1&&routes.length<=100&&
      routes.every(p=>p.startsWith("/")&&p.length<=512)&&Number.isInteger(budget)&&budget>=1&&budget<=maxRequests&&
      Number.isInteger(hours)&&hours>=1&&hours<=168;
  const lockedPending=pending.current!==null;
  function create(e:FormEvent){
    e.preventDefault();if((!valid&&!pending.current)||lock.current)return;
    const body=JSON.stringify({origin,paths:routes,max_requests:budget,validity_hours:hours});
    if(!pending.current)pending.current={key:newKey(),body};
    const intent=pending.current;
    void perform(async()=>{
      await request<Target>("",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:intent.body});
      pending.current=null;if(active.current){setOrigin("");setPaths("/");setShowForm(false);}
    });
  }
  function change(target:Target,action:"approve"|"revoke"){
    if(action==="approve"&&confirmed!==target.id)return;
    void perform(async()=>{
      await request<Target>("/"+encodeURIComponent(target.id)+"/"+action,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({policy_sha256:target.policy_sha256,confirm:true})});
      if(active.current)setConfirmed(null);
    });
  }
  return <section className="panel target-config" data-testid="target-config">
    <div className="section-head"><h2>External target configuration</h2><button className="primary" disabled={!loaded||busy||showForm||items.length>=20} onClick={()=>{setError("");setShowForm(true)}}>+ Configure URL</button></div>
    <p className="muted">Configuration and approval only. External execution is disabled. Fixture runs remain unchanged.</p>
    {showForm&&<form className="form-stack" onSubmit={create}>
      <label htmlFor="target-origin">Base URL (HTTPS origin)</label>
      <input id="target-origin" placeholder="https://staging.example.com" maxLength={261} value={origin} disabled={busy||lockedPending} onChange={e=>{edit();setOrigin(e.target.value)}}/>
      <label htmlFor="target-paths">Exact GET routes (one per line)</label>
      <textarea id="target-paths" rows={3} maxLength={51300} value={paths} disabled={busy||lockedPending} onChange={e=>{edit();setPaths(e.target.value)}}/>
      <p className="muted">Use only authorized read-only routes. Do not enter credentials, tokens, private data, query strings or fragments.</p>
      <div className="budget-fields">
        <label>Target request limit<input type="number" min={1} max={maxRequests} value={Number.isFinite(budget)?budget:""} disabled={busy||lockedPending} onChange={e=>{edit();setBudget(e.target.valueAsNumber)}}/></label>
        <label>Approval validity (hours)<input type="number" min={1} max={168} value={Number.isFinite(hours)?hours:""} disabled={busy||lockedPending} onChange={e=>{edit();setHours(e.target.valueAsNumber)}}/></label>
      </div>
      <button className="primary" disabled={!loaded||busy||(!valid&&!lockedPending)||items.length>=20}>{lockedPending?"Retry target draft":"Save target draft"}</button>
      <button type="button" disabled={busy||lockedPending} onClick={()=>{setShowForm(false);setOrigin("");setPaths("/");setError("")}}>Cancel</button>
    </form>}
    <div className="section-head"><h3>Saved target policies</h3><button disabled={busy} onClick={()=>void perform(async()=>{})}>Refresh targets</button></div>
    {!loaded&&<p className="muted">Loading target policies…</p>}
    {loaded&&!items.length&&<p className="muted">No external URL configured.</p>}
    {items.map(target=><div key={target.id} className="target-policy" data-testid="target-policy">
      <div className="section-head"><strong className="mono">{target.origin}</strong><span className="badge">{target.status}</span></div>
      <p className="mono">{target.paths.join(" · ")}</p>
      <p className="muted">GET only · {target.max_requests} requests · {target.validity_hours}h validity</p>
      {target.expires_at&&<p className="muted">Expires: {new Date(target.expires_at).toLocaleString()}</p>}
      {target.status==="draft"&&<><label className="target-confirm"><input type="checkbox" checked={confirmed===target.id} disabled={busy} onChange={e=>setConfirmed(e.target.checked?target.id:null)}/> I am authorized to test this exact origin and these read-only routes.</label>
      <button disabled={busy||confirmed!==target.id} onClick={()=>change(target,"approve")}>Approve read policy</button></>}
      {target.status!=="revoked"&&<button disabled={busy} onClick={()=>change(target,"revoke")}>Revoke policy</button>}
      <button type="button" onClick={()=>setPreviewTarget(id=>id===target.id?null:target.id)}>{previewTarget===target.id?"Close OpenAPI preview":"Preview OpenAPI contract"}</button>
      {previewTarget===target.id&&<OpenApiPreview key={target.id} token={token} base={base} target={target}/>}
    </div>)}
    {error&&<p role="alert" className="error">{error}</p>}
    <p className="muted">Policies cannot be edited or renewed in place. Create a new draft for a different scope or validity. Maximum 20 records per environment.</p>
  </section>;
}
