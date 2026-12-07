import { useEffect, useRef, useState } from "react";

type Candidate={source_run_id:string;source_ref:string;source_report_sha256:string;plan_sha256:string;kind:"navigation"|"form";label:string;expected:string;imported_at?:string};
type Saved=Candidate & {id:string;project_id:string;environment_id:string;created_at:string};
type Library={items:Saved[];candidates:Candidate[];candidate_window:number;candidate_window_truncated:boolean;max_saved:number;project_id:string;environment_id:string};
type Mode="clean"|"defective";
type Props={token:string;projectId:string;environmentId:string;newKey:()=>string;onQueued:(id:string)=>void};
type Pending={testId:string;mode:Mode;key:string};
const short=(s:string)=>s.slice(0,8);
const sourceKey=(c:Candidate)=>c.source_run_id+"/"+c.source_ref;

export function TestLibrary({token,projectId,environmentId,newKey,onQueued}:Props){
  const [data,setData]=useState<Library|null>(null),[error,setError]=useState(""),[revision,setRevision]=useState(0);
  const [busy,setBusy]=useState(false),[mode,setMode]=useState<Mode>("clean"),[query,setQuery]=useState("");
  const [pending,setPending]=useState<Pending|null>(null);
  const alive=useRef(false),lock=useRef(false),mutation=useRef<AbortController|null>(null);
  const base="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/test-library";
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;mutation.current?.abort();}},[base,token]);
  useEffect(()=>{
    const controller=new AbortController();setData(null);setError("");
    if(environmentId==="all")return()=>controller.abort();
    fetch(base,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw new Error("Library request failed: HTTP "+r.status);return r.json() as Promise<Library>})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||
          d.items.some(t=>t.project_id!==projectId||t.environment_id!==environmentId))throw new Error("Unexpected library scope");setData(d)})
      .catch(e=>{if(!controller.signal.aborted)setError(String(e.message??e))});
    return()=>controller.abort();
  },[base,token,environmentId,projectId,revision]);
  async function act(action:(signal:AbortSignal)=>Promise<void>){
    if(lock.current)return;
    const controller=new AbortController();mutation.current=controller;lock.current=true;setBusy(true);setError("");
    try{await action(controller.signal)}catch(e){if(alive.current&&!controller.signal.aborted)setError(e instanceof Error?e.message:"Library operation failed")}
    finally{if(mutation.current===controller){mutation.current=null;lock.current=false;if(alive.current)setBusy(false)}}
  }
  async function request(path:string,signal:AbortSignal,options:RequestInit={}){
    const headers=new Headers(options.headers);headers.set("Authorization","Bearer "+token);
    return fetch(base+path,{...options,headers,cache:"no-store",signal});
  }
  function save(candidate:Candidate){void act(async signal=>{
    const response=await request("/sources/"+encodeURIComponent(candidate.source_run_id)+"/"+encodeURIComponent(candidate.source_ref),signal,{method:"PUT"});
    if(!response.ok)throw new Error("Save failed: HTTP "+response.status);
    const item:Saved=await response.json();
    if(item.project_id!==projectId||item.environment_id!==environmentId||sourceKey(item)!==sourceKey(candidate)||item.plan_sha256!==candidate.plan_sha256||item.source_report_sha256!==candidate.source_report_sha256)throw new Error("Unexpected saved test identity");
    if(alive.current&&!signal.aborted)setRevision(r=>r+1);
  })}
  function replay(item:Saved){if(lock.current||(pending&&pending.testId!==item.id))return;
    const intent=pending??{testId:item.id,mode,key:newKey()};setPending(intent);
    void act(async signal=>{
      const response=await request("/"+encodeURIComponent(item.id)+"/replay",signal,{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":intent.key},body:JSON.stringify({mode:intent.mode})});
      if(!response.ok){if(response.status>=400&&response.status<500&&alive.current&&!signal.aborted)setPending(null);throw new Error("Replay failed: HTTP "+response.status)}
      const job=await response.json();
      if(job.project_id!==projectId||job.environment_id!==environmentId||job.source_run_id!==item.source_run_id||job.source_state_id!==item.source_ref||job.mode!==intent.mode)throw new Error("Unexpected replay identity");
      if(alive.current&&!signal.aborted){setPending(null);onQueued(job.id)}
    })
  }
  function download(item:Saved){void act(async signal=>{
    const response=await request("/"+encodeURIComponent(item.id)+"/regression",signal);
    if(!response.ok)throw new Error("Export failed: HTTP "+response.status);
    const blob=await response.blob();if(!alive.current||signal.aborted)return;
    const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="qaforge-test-"+item.id+".spec.ts";document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  })}
  if(environmentId==="all")return <section className="panel empty"><h2>Select a specific environment</h2><p>Saved tests are bound to their source environment.</p></section>;
  const matches=(item:Candidate)=>[item.label,item.kind,item.source_ref,item.source_run_id].join(" ").toLowerCase().includes(query.trim().toLowerCase());
  return <div data-testid="test-library"><section className="panel"><div className="section-head"><div><h2>Saved regression tests</h2><p className="muted">Immutable references to reproducibly confirmed fixture findings. Export or replay one test using the existing isolated dispatcher. No external execution.</p></div><button disabled={busy||pending!==null} onClick={()=>setRevision(r=>r+1)}>Refresh library</button></div>
    <div className="controls"><label className="field-stack">Search tests<input type="search" value={query} onChange={e=>setQuery(e.target.value)}/></label><label className="field-stack">Replay fixture<select aria-label="Saved test replay mode" value={mode} disabled={busy||pending!==null} onChange={e=>setMode(e.target.value as Mode)}><option value="clean">Clean</option><option value="defective">Defective</option></select></label></div>
    {error&&<p role="alert" className="error">{error}</p>}{!data&&!error&&<p role="status">Loading test library…</p>}
    {data&&<><p>{data.items.length} / {data.max_saved} saved tests</p><div className="table-scroll"><table aria-label="Saved tests"><thead><tr><th>Test</th><th>Healthy oracle</th><th>Source report</th><th>Actions</th></tr></thead><tbody>
      {data.items.filter(matches).map(item=><tr key={item.id} data-saved-test={item.id}><td>{item.label}<small className="muted"> · {item.kind}</small></td><td>{item.expected}</td><td className="mono">{short(item.source_run_id)}</td><td><button disabled={busy||pending!==null} onClick={()=>download(item)}>Export Playwright test</button> <button disabled={busy||(pending!==null&&pending.testId!==item.id)} onClick={()=>replay(item)}>{pending?.testId===item.id?"Retry replay":"Replay saved test"}</button></td></tr>)}
      {!data.items.filter(matches).length&&<tr><td colSpan={4}>No matching saved tests.</td></tr>}
    </tbody></table></div></>}
  </section>{data&&<section className="panel"><h2>Available source cases</h2><p className="muted">Replayable confirmed findings from the latest {data.candidate_window} completed fixture reports. {data.candidate_window_truncated?"Older reports are outside this discovery window.":""} Saving does not execute a test.</p>
    <div className="table-scroll"><table aria-label="Available source cases"><thead><tr><th>Test</th><th>Healthy oracle</th><th>Source report</th><th>Action</th></tr></thead><tbody>
      {data.candidates.filter(matches).map(item=><tr key={sourceKey(item)} data-source-ref={item.source_ref}><td>{item.label}</td><td>{item.expected}</td><td className="mono">{short(item.source_run_id)}</td><td><button disabled={busy||pending!==null||data.items.length>=data.max_saved} onClick={()=>save(item)}>Save test</button></td></tr>)}
      {!data.candidates.filter(matches).length&&<tr><td colSpan={4}>No matching replayable cases.</td></tr>}
    </tbody></table></div></section>}</div>;
}
