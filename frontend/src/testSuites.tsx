import { useEffect, useRef, useState } from "react";
import { errorText, humanizeEnum, isDefinitiveRejection, toApiError } from "./ui";
type Mode="clean"|"defective";
type Saved={id:string;label:string;kind:string;project_id:string;environment_id:string};
type Suite={id:string;name:string;project_id:string;environment_id:string;members:{ordinal:number;test_id:string}[]};
type Item={ordinal:number;test_id:string;job_id:string;status:string;replay_result:{outcome:string}|null;failure_code:string|null};
type Run={id:string;suite_id:string;suite_name:string;mode:Mode;build_ref:string|null;status:string;outcome:string|null;counts:Record<string,number>;total:number;items:Item[];project_id:string;environment_id:string};
type Workspace={project_id:string;environment_id:string;suites:Suite[];runs:Run[];run_window:number;run_window_truncated:boolean};
type Props={token:string;projectId:string;environmentId:string;newKey:()=>string;onOpenJob:(id:string)=>void};
type Pending={path:string;body:string;key:string};
export function TestSuites({token,projectId,environmentId,newKey,onOpenJob}:Props){
  const [data,setData]=useState<Workspace|null>(null),[tests,setTests]=useState<Saved[]>([]);
  const [name,setName]=useState(""),[ids,setIds]=useState<string[]>([]),[mode,setMode]=useState<Mode>("clean");
  const [buildRef,setBuildRef]=useState("");
  const [creating,setCreating]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[revision,setRevision]=useState(0),[pending,setPending]=useState<Pending|null>(null);
  const lock=useRef(false),mutation=useRef<AbortController|null>(null);
  const prefix="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId);
  useEffect(()=>()=>mutation.current?.abort(),[prefix,token]);
  useEffect(()=>{
    const controller=new AbortController();
    if(environmentId==="all")return()=>controller.abort();
    async function read<T>(suffix:string):Promise<T>{
      const response=await fetch(prefix+suffix,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal});
      if(!response.ok)throw await toApiError(response);
      return response.json();
    }
    Promise.all([read<Workspace>("/test-suites"),read<{items:Saved[];project_id:string;environment_id:string}>("/test-library")])
      .then(([workspace,library])=>{
        if(controller.signal.aborted)return;
        if(workspace.project_id!==projectId||workspace.environment_id!==environmentId||
           library.project_id!==projectId||library.environment_id!==environmentId||
           [...workspace.suites,...workspace.runs,...library.items].some(item=>item.project_id!==projectId||item.environment_id!==environmentId))throw new Error("Unexpected suite scope");
        setData(workspace);setTests(library.items);
      }).catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"Workspace unavailable."))});
    return()=>controller.abort();
  },[prefix,token,environmentId,projectId,revision]);
  function submit(path:string,body:string){
    if(lock.current||(pending&&(pending.path!==path||pending.body!==body)))return;
    const intent=pending??{path,body,key:newKey()};
    setPending(intent);setBusy(true);setError("");lock.current=true;
    const controller=new AbortController();mutation.current=controller;
    void (async()=>{
      try{
        const response=await fetch(prefix+intent.path,{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json","Idempotency-Key":intent.key},body:intent.body,signal:controller.signal,cache:"no-store"});
        if(!response.ok){
          const err=await toApiError(response);
          if(!controller.signal.aborted&&isDefinitiveRejection(err))setPending(null);
          throw err;
        }
        const item=await response.json();
        if(item.project_id!==projectId||item.environment_id!==environmentId||item.id!==intent.key)throw new Error("Unexpected operation identity");
        if(!controller.signal.aborted){setPending(null);if(intent.path==="/test-suites"){setName("");setIds([]);setCreating(false)}setRevision(r=>r+1)}
      }catch(e){if(!controller.signal.aborted)setError(errorText(e,"Suite operation failed."))}
      finally{if(mutation.current===controller){mutation.current=null;lock.current=false;if(!controller.signal.aborted)setBusy(false)}}
    })();
  }
  if(environmentId==="all")return <section className="panel empty"><h2>Select a specific environment</h2><p>Suites contain tests from one environment only.</p></section>;
  const label=(id:string)=>tests.find(t=>t.id===id)?.label??id.slice(0,8);
  const blocked=busy||pending!==null;
  return <div data-testid="test-suites">
    <section className="panel"><div className="section-head"><h2>Test suite management</h2><div className="form-actions"><button disabled={busy} onClick={()=>setRevision(r=>r+1)}>Refresh suites</button><button className="primary" disabled={blocked||!data||data.suites.length>=20} aria-expanded={creating} onClick={()=>{setCreating(v=>!v);setName("");setIds([])}}>{creating?"Close editor":"+ New suite"}</button></div></div>
      <p className="muted">Choose up to 10 saved tests. Membership is immutable. The existing dispatcher runs each isolated fixture replay; no external execution.</p>
      {error&&<p role="alert" className="error">{error}</p>}
      {pending&&!busy&&<div className="controls"><button onClick={()=>submit(pending.path,pending.body)}>Retry pending operation</button><span className="muted">Retry uses the same request identity.</span></div>}
      {creating&&<form className="form-stack suite-editor" onSubmit={event=>{event.preventDefault();submit("/test-suites",JSON.stringify({name:name.trim(),test_ids:ids}))}}>
        <label>Suite name<input maxLength={80} value={name} disabled={blocked} onChange={event=>setName(event.target.value)}/></label>
        <div className="suite-members">{tests.map(test=><label key={test.id} className="target-confirm"><input type="checkbox" checked={ids.includes(test.id)} disabled={blocked||(!ids.includes(test.id)&&ids.length>=10)} onChange={event=>setIds(prev=>event.target.checked?[...prev,test.id]:prev.filter(id=>id!==test.id))}/><span>{test.label} · {test.kind}</span></label>)}</div>
        {!tests.length&&<p className="muted">Save tests in Test library first.</p>}
        <div className="form-actions"><button type="button" disabled={blocked} onClick={()=>{setCreating(false);setName("");setIds([])}}>Cancel</button><button type="submit" className="primary" disabled={blocked||!data||!name.trim()||!ids.length||data.suites.length>=20}>Save suite</button></div>
      </form>}
    </section>
    <section className="panel"><h2>Saved suites</h2><label className="field-stack">Build label (optional)<input maxLength={80} value={buildRef} disabled={blocked} onChange={event=>setBuildRef(event.target.value)} placeholder="e.g. build-2026.12.06"/></label><p className="muted">Operator label only, not verified build identity. Required for regression comparison.</p><label className="field-stack">Suite fixture mode<select value={mode} disabled={blocked} onChange={event=>setMode(event.target.value as Mode)}><option value="clean">Clean</option><option value="defective">Defective</option></select></label>
      {data?.suites.map(suite=><article className="finding" key={suite.id} data-suite-id={suite.id}><h3>{suite.name}</h3><ol>{suite.members.map(m=><li key={m.test_id}>{label(m.test_id)}</li>)}</ol><button disabled={blocked||(buildRef!==""&&!/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(buildRef))} onClick={()=>submit("/test-suites/"+suite.id+"/runs",JSON.stringify({mode,build_ref:buildRef||null}))}>Run suite</button></article>)}
      {data&&!data.suites.length&&<p className="muted">No saved suites.</p>}
    </section>
    <section className="panel"><h2>Suite execution history</h2><p className="muted">Latest {data?.run_window??20} groups. Refresh to see dispatcher progress. Not observed is not proof of a general fix. Failed, cancelled or inconclusive members make a group incomplete.</p>
      {data?.run_window_truncated&&<p className="muted">Older executions are outside this history window.</p>}
      {data?.runs.map(run=><article className="finding" key={run.id} data-suite-run={run.id}><h3>{run.suite_name} · {humanizeEnum(run.mode)} · {run.build_ref??"Unlabelled"}</h3><p data-testid="suite-outcome">{run.status} · {humanizeEnum(run.outcome,"Pending")}</p><p>{run.counts.not_observed} not observed · {run.counts.reproduced} reproduced · {run.counts.failed+run.counts.cancelled+run.counts.inconclusive} incomplete / {run.total}</p><div className="table-scroll"><table aria-label="Suite member results"><thead><tr><th>Test</th><th>Status</th><th>Observation</th><th>Job</th></tr></thead><tbody>
        {run.items.map(item=><tr key={item.job_id}><td>{label(item.test_id)}</td><td><span className={"badge "+item.status}>{item.status}</span></td><td>{humanizeEnum(item.replay_result?.outcome??item.failure_code)}</td><td><button onClick={()=>onOpenJob(item.job_id)}>Open job</button></td></tr>)}
      </tbody></table></div></article>)}
      {data&&!data.runs.length&&<p className="muted">No suite executions.</p>}
    </section>
  </div>;
}
