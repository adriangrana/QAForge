import { useEffect, useRef, useState } from "react";
import { errorText, humanizeEnum, toApiError } from "./ui";
type Run={id:string;build_ref:string|null;mode:string;status:string;outcome:string|null};
type Workspace={project_id:string;environment_id:string;suite_id:string;suite_name:string;baseline:Run|null;runs:Run[];eligible_baseline_ids:string[];window_truncated:boolean};
type Comparison={schema:string;classification:string;build_identity:string;project_id:string;environment_id:string;suite_id:string;baseline:Run;candidate:Run;counts:Record<string,number>;complete:boolean;items:{test_id:string;ordinal:number;baseline_job_id:string;candidate_job_id:string;baseline_outcome:string;candidate_outcome:string|null;candidate_status:string;change:string}[]};
type Suite={id:string;name:string;project_id:string;environment_id:string};
type Props={token:string;projectId:string;environmentId:string;onOpenJob:(id:string)=>void};
const display=(run:Run)=>`${run.build_ref??"Unlabelled"} · ${humanizeEnum(run.mode)} · ${humanizeEnum(run.outcome??run.status)} · ${run.id.slice(0,8)}`;
const changes:Record<string,string>={newly_reproduced:"Newly reproduced",no_longer_observed:"No longer observed",unchanged:"Unchanged",incomparable:"Incomparable"};

function RegressionDetail({token,base,suiteId,projectId,environmentId,onOpenJob}:Props&{base:string;suiteId:string}){
  const [data,setData]=useState<Workspace|null>(null),[selection,setSelection]=useState(""),[candidate,setCandidate]=useState(""),[result,setResult]=useState<Comparison|null>(null);
  const [revision,setRevision]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const mutation=useRef<AbortController|null>(null);
  const root=base+"/regressions/"+encodeURIComponent(suiteId);
  useEffect(()=>()=>mutation.current?.abort(),[root,token]);
  useEffect(()=>{
    const controller=new AbortController();setData(null);setResult(null);setCandidate("");setSelection("");setError("");
    fetch(root,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json() as Promise<Workspace>})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||d.suite_id!==suiteId)throw new Error("Unexpected regression scope");setData(d)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"Regression history unavailable."))});
    return()=>controller.abort();
  },[root,token,projectId,environmentId,suiteId,revision]);
  useEffect(()=>{
    const controller=new AbortController();setResult(null);setError("");
    if(!candidate||!data?.baseline)return()=>controller.abort();
    const before=data.baseline.id;
    fetch(root+"/compare/"+encodeURIComponent(candidate),{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json() as Promise<Comparison>})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||d.suite_id!==suiteId||d.baseline.id!==before||d.candidate.id!==candidate||d.schema!=="fixture-regression-v1"||d.classification!=="comparison_only"||d.build_identity!=="operator_label")throw new Error("Unexpected comparison identity");setResult(d)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"Comparison unavailable."))});
    return()=>controller.abort();
  },[root,token,candidate,data,projectId,environmentId,suiteId]);
  async function save(){
    if(mutation.current||!data?.eligible_baseline_ids.includes(selection)||data.baseline)return;
    const controller=new AbortController();mutation.current=controller;setBusy(true);setError("");
    try{
      const response=await fetch(root+"/baseline/"+encodeURIComponent(selection),{method:"PUT",headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal});
      if(!response.ok)throw await toApiError(response);
      const item=await response.json();
      if(item.project_id!==projectId||item.environment_id!==environmentId||item.suite_id!==suiteId||item.run_id!==selection)throw new Error("Unexpected baseline identity");
      if(!controller.signal.aborted)setRevision(r=>r+1);
    }catch(e){if(!controller.signal.aborted)setError(errorText(e,"Baseline unavailable."))}
    finally{if(mutation.current===controller){mutation.current=null;if(!controller.signal.aborted)setBusy(false)}}
  }
  return <section className="panel" data-testid="regression-detail">
    <div className="section-head"><h2>Reference and candidate</h2><button disabled={busy} onClick={()=>setRevision(r=>r+1)}>Refresh regressions</button></div>
    <p className="muted">Same immutable suite, source plans and execution budgets. Build labels are operator supplied, not attested build identities. This compares controlled fixture evidence only.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    {!data&&!error&&<p role="status">Loading regression history…</p>}
    {data&&<>{data.window_truncated&&<p className="muted">Latest 20 executions; the saved baseline is retained outside this window.</p>}
      {data.baseline?<p data-testid="regression-baseline">Baseline: {display(data.baseline)}</p>:<>
        <label className="field-stack">Baseline run<select aria-label="Baseline run" value={selection} disabled={busy} onChange={e=>setSelection(e.target.value)}><option value="">Choose completed labelled run</option>{data.runs.filter(r=>data.eligible_baseline_ids.includes(r.id)).map(r=><option key={r.id} value={r.id}>{display(r)}</option>)}</select></label>
        <button disabled={busy||!selection} onClick={save}>Save immutable baseline</button>
        {!data.eligible_baseline_ids.length&&<p>No fully observed labelled run available. Run a suite with a build label first.</p>}
      </>}
      {data.baseline&&<label className="field-stack">Candidate run<select aria-label="Candidate run" value={candidate} onChange={e=>{setCandidate(e.target.value);setResult(null)}}><option value="">Choose terminal labelled run</option>{data.runs.filter(r=>r.id!==data.baseline?.id&&r.build_ref&&r.status==="terminal").map(r=><option key={r.id} value={r.id}>{display(r)}</option>)}</select></label>}
      {result&&result.candidate.id===candidate&&<div data-testid="regression-comparison"><p>{result.complete?"Complete comparison":"Incomplete comparison — no all-clear"}</p>
        <div className="metrics"><div><span>Newly reproduced</span><strong data-testid="regression-new">{result.counts.newly_reproduced}</strong></div><div><span>No longer observed</span><strong>{result.counts.no_longer_observed}</strong></div><div><span>Incomparable</span><strong data-testid="regression-incomparable">{result.counts.incomparable}</strong></div><div><span>Unchanged</span><strong>{result.counts.unchanged}</strong></div></div>
        <p className="muted">Not observed is not proof of a general fix. A failed, cancelled or inconclusive test cannot establish absence.</p>
        <div className="table-scroll"><table aria-label="Regression comparison"><thead><tr><th>Test</th><th>Baseline</th><th>Candidate</th><th>Change</th><th>Evidence</th></tr></thead><tbody>{result.items.map(item=><tr key={item.test_id}><td>#{item.ordinal} · {item.test_id.slice(0,8)}</td><td>{humanizeEnum(item.baseline_outcome)}</td><td>{humanizeEnum(item.candidate_outcome??item.candidate_status)}</td><td>{changes[item.change]??humanizeEnum(item.change)}</td><td><button onClick={()=>onOpenJob(item.baseline_job_id)}>Baseline job</button> <button onClick={()=>onOpenJob(item.candidate_job_id)}>Candidate job</button></td></tr>)}</tbody></table></div>
      </div>}
    </>}
  </section>;
}
export function Regressions({token,projectId,environmentId,onOpenJob}:Props){
  const [suites,setSuites]=useState<Suite[]>([]),[selected,setSelected]=useState(""),[error,setError]=useState(""),[loaded,setLoaded]=useState(false);
  const base="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId);
  useEffect(()=>{
    const controller=new AbortController();
    if(environmentId==="all")return()=>controller.abort();
    fetch(base+"/test-suites",{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:controller.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return r.json()})
      .then(d=>{if(controller.signal.aborted)return;if(d.project_id!==projectId||d.environment_id!==environmentId||d.suites.some((s:Suite)=>s.project_id!==projectId||s.environment_id!==environmentId))throw new Error("Unexpected suite scope");setSuites(d.suites);setLoaded(true)})
      .catch(e=>{if(!controller.signal.aborted)setError(errorText(e,"Suites unavailable."))});
    return()=>controller.abort();
  },[base,token,environmentId,projectId]);
  if(environmentId==="all")return <section className="panel empty"><h2>Select a specific environment</h2><p>Regression baselines are environment scoped.</p></section>;
  return <div data-testid="regressions"><section className="panel"><h2>Regression suites</h2>{error&&<p role="alert" className="error">{error}</p>}
    {loaded&&!suites.length?<p>No saved suites.</p>:<label className="field-stack">Regression suite<select aria-label="Regression suite" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Choose a suite</option>{suites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>}
    </section>{selected&&<RegressionDetail key={selected} base={base} suiteId={selected} token={token} projectId={projectId} environmentId={environmentId} onOpenJob={onOpenJob}/>}</div>;
}
