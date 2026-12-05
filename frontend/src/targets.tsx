import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

type Target = {
  id:string; origin:string; paths:string[]; max_requests:number; validity_hours:number;
  policy_sha256:string; status:"draft"|"approved"|"expired"|"revoked"|"not_yet_valid";
  expires_at:string|null; execution_enabled:false;
};
type Props = {token:string; projectId:string; environmentId:string; maxRequests:number; newKey:()=>string};

export function TargetConfiguration({token,projectId,environmentId,maxRequests,newKey}:Props) {
  const base="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/targets";
  const [items,setItems]=useState<Target[]>([]),[loaded,setLoaded]=useState(false),[error,setError]=useState("");
  const [origin,setOrigin]=useState(""),[paths,setPaths]=useState("/"),[budget,setBudget]=useState(Math.min(20,maxRequests)),[hours,setHours]=useState(24);
  const [busy,setBusy]=useState(false),[confirmed,setConfirmed]=useState<string|null>(null),[showForm,setShowForm]=useState(false);
  const active=useRef(false),lock=useRef(false),refreshSequence=useRef(0),pending=useRef<{key:string;body:string}|null>(null);
  async function request<T>(suffix:string,options:RequestInit={}):Promise<T>{
    const headers=new Headers(options.headers);headers.set("Authorization","Bearer "+token);
    const response=await fetch(base+suffix,{...options,headers,cache:"no-store"});
    if(!response.ok)throw new Error("Request failed: HTTP "+response.status);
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
    catch(e){if(active.current)setError(e instanceof Error?e.message:"Request failed. Retry.");}
    finally{lock.current=false;if(active.current)setBusy(false);}
  }
  function edit(){pending.current=null;}
  const routes=paths.split("\n").map(p=>p.trim()).filter(Boolean);
  const valid=origin.startsWith("https://")&&routes.length>=1&&routes.length<=100&&
      routes.every(p=>p.startsWith("/")&&p.length<=512)&&Number.isInteger(budget)&&budget>=1&&budget<=maxRequests&&
      Number.isInteger(hours)&&hours>=1&&hours<=168;
  function create(e:FormEvent){
    e.preventDefault();if(!valid||lock.current)return;
    const body=JSON.stringify({origin,paths:routes,max_requests:budget,validity_hours:hours});
    if(!pending.current||pending.current.body!==body)pending.current={key:newKey(),body};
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
      <input id="target-origin" placeholder="https://staging.example.com" maxLength={261} value={origin} disabled={busy} onChange={e=>{edit();setOrigin(e.target.value)}}/>
      <label htmlFor="target-paths">Exact GET routes (one per line)</label>
      <textarea id="target-paths" rows={3} maxLength={51300} value={paths} disabled={busy} onChange={e=>{edit();setPaths(e.target.value)}}/>
      <p className="muted">Use only authorized read-only routes. Do not enter credentials, tokens, private data, query strings or fragments.</p>
      <div className="budget-fields">
        <label>Target request limit<input type="number" min={1} max={maxRequests} value={Number.isFinite(budget)?budget:""} disabled={busy} onChange={e=>{edit();setBudget(e.target.valueAsNumber)}}/></label>
        <label>Approval validity (hours)<input type="number" min={1} max={168} value={Number.isFinite(hours)?hours:""} disabled={busy} onChange={e=>{edit();setHours(e.target.valueAsNumber)}}/></label>
      </div>
      <button className="primary" disabled={!loaded||busy||!valid||items.length>=20}>Save target draft</button>
      <button type="button" disabled={busy||pending.current!==null} onClick={()=>{setShowForm(false);setOrigin("");setPaths("/");setError("")}}>Cancel</button>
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
    </div>)}
    {error&&<p role="alert" className="error">{error}</p>}
    <p className="muted">Policies cannot be edited or renewed in place. Create a new draft for a different scope or validity. Maximum 20 records per environment.</p>
  </section>;
}
