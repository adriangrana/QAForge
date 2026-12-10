import { useEffect, useRef, useState } from "react";
import { errorText, isDefinitiveRejection, toApiError } from "./ui";

type Profile="clean"|"defective";
type Run={id:string;project_id:string;environment_id:string;profile:Profile;origin:string;status:string;
  requests_used:number;max_requests:number;seconds:number;session_id:string|null;report_sha256:string|null;external_execution:false};
type Props={token:string;projectId:string;environmentId:string;maxStates:number;maxRequests:number;seconds:number;newKey:()=>string;onOpenReport?:(sessionId:string)=>void};

export function LabRuns({token,projectId,environmentId,maxStates,maxRequests,seconds,newKey,onOpenReport}:Props){
  const base="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/lab-runs";
  const [items,setItems]=useState<Run[]>([]),[loaded,setLoaded]=useState(false),[profile,setProfile]=useState<Profile>("defective"),
    [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const pending=useRef<{key:string;profile:Profile}|null>(null),lock=useRef(false),active=useRef(false),sequence=useRef(0);
  const eligible=maxStates>=4&&maxRequests>=4&&seconds>=35;
  async function request<T>(suffix:string,options:RequestInit={}):Promise<T>{
    const headers=new Headers(options.headers);headers.set("Authorization","Bearer "+token);
    const response=await fetch(base+suffix,{...options,headers,cache:"no-store"});
    if(!response.ok)throw await toApiError(response);
    return response.json() as Promise<T>;
  }
  async function refresh(){
    const n=++sequence.current;
    const result=await request<{items:Run[];external_execution:false}>("");
    if(result.external_execution!==false||result.items.some(r=>r.project_id!==projectId||r.environment_id!==environmentId||r.external_execution!==false))throw new Error("Unexpected lab scope");
    if(active.current&&n===sequence.current){setItems(result.items);setLoaded(true);}
  }
  useEffect(()=>{
    active.current=true;
    const poll=()=>{if(!lock.current)void refresh().then(()=>{if(active.current)setError(prev=>prev==="Lab history unavailable."?"":prev)}).catch(()=>{if(active.current)setError("Lab history unavailable.")})};
    poll();const timer=setInterval(poll,1500);
    return()=>{active.current=false;sequence.current++;clearInterval(timer)};
  },[base,token]);
  async function run(){
    if(lock.current||!eligible||!confirmed)return;
    const intent=pending.current??{key:newKey(),profile};pending.current=intent;
    lock.current=true;setBusy(true);setError("");sequence.current++;
    try{
      await request<Run>("",{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},
        body:JSON.stringify({profile:intent.profile,confirm:true})});
      pending.current=null;if(active.current)setConfirmed(false);await refresh();
    }catch(e){
      if(isDefinitiveRejection(e))pending.current=null;
      if(active.current)setError(errorText(e,"Lab launch unavailable."));
    }
    finally{lock.current=false;if(active.current)setBusy(false)}
  }
  async function cancel(id:string){
    if(lock.current)return;lock.current=true;setBusy(true);setError("");sequence.current++;
    try{await request<Run>("/"+encodeURIComponent(id)+"/cancel",{method:"POST"});await refresh()}
    catch(e){if(active.current)setError(errorText(e,"Cancellation unavailable."))}
    finally{lock.current=false;if(active.current)setBusy(false)}
  }
  return <section className="panel lab-panel" data-testid="lab-runs">
    <div className="section-head"><div><h2>Northstar Test Lab</h2><p className="muted lab-lead">Launch an independent fictional application inside a private Docker network. No external URL, customer data or published target port. Four GET requests, four pages, 35 seconds of supervised browser execution.</p></div><span className="badge">Controlled · Read only</span></div>
    {!eligible&&<p role="status" className="notice">This environment needs at least four states, four requests and 35 seconds.</p>}
    <div className="lab-launch-bar">
      <label className="lab-version-field">Lab version<select value={profile} disabled={busy||pending.current!==null} onChange={e=>setProfile(e.target.value as Profile)}><option value="defective">Defective</option><option value="clean">Clean</option></select></label>
      <label className="target-confirm target-confirm-touch lab-confirm-field"><input type="checkbox" checked={confirmed} disabled={busy||pending.current!==null} onChange={e=>setConfirmed(e.target.checked)}/><span>Authorize this isolated read-only lab run.</span></label>
      <button className="primary lab-launch-btn" disabled={!loaded||!eligible||busy||!confirmed} onClick={()=>void run()}>{busy?"Submitting…":pending.current?"Retry lab launch":"Launch lab exploration"}</button>
    </div>
    {error&&<p role="alert" className="error">{error}</p>}
    <div className="lab-history-block">
      <div className="section-head"><h3>Lab execution history</h3>{loaded&&<span className="badge">{items.length}</span>}</div>
      {!loaded?<p className="muted">Loading lab runs…</p>:!items.length?<p className="muted">No lab runs in this environment.</p>:<div className="table-scroll"><table aria-label="Lab runs"><thead><tr><th>Version</th><th>Status</th><th>Requests</th><th>Report</th></tr></thead><tbody>
        {items.map(r=><tr key={r.id} data-lab-id={r.id}><td className="cap-cell">{r.profile}</td><td><span className={"badge "+r.status}>{r.status}</span></td><td>{r.requests_used}/{r.max_requests}</td><td>
          {r.status==="completed"&&r.report_sha256&&r.session_id?(onOpenReport?<button type="button" onClick={()=>onOpenReport(r.session_id!)}>Open report</button>:<span>Saved in Reports → Static observations</span>):
            ["queued","running","finalizing"].includes(r.status)?<button type="button" disabled={busy} onClick={()=>void cancel(r.id)}>Cancel lab run</button>:
            r.status==="revoking"||r.status==="interrupted"||r.status==="revoked"?<span>Admission stopped; host cleanup may be required.</span>:<span>No completed report</span>}
        </td></tr>)}
      </tbody></table></div>}
    </div>
    <p className="muted lab-footnote">Queued runs wait for the local host dispatcher. Revocation denies further admission; it does not undo a GET already sent. External execution remains disabled.</p>
  </section>;
}
