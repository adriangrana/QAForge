import { useEffect, useState } from "react";
import { errorText, HttpStatusBadge, toApiError } from "./ui";

type StopReason = "frontier_exhausted"|"page_limit"|"deadline";
type Summary = {
  session_id:string; target_id:string; project_id:string; environment_id:string;
  origin:string; source_kind:"controlled_fixture"; imported_at:string; report_sha256:string;
  stop_reason:StopReason; observed_count:number; unavailable_count:number;
};
type Observation = {path:string; http_status:200|404|500|null; outcome:"observed"|"unavailable"; links_truncated:boolean};
type Detail = Omit<Summary,"stop_reason"|"observed_count"|"unavailable_count"> & {report:{
  version:"static-observations-v1"; source_kind:"controlled_fixture"; classification:"observations_only";
  states:Observation[]; observed_links:[string,string][]; stop_reason:StopReason;
  requests_used:number; observed_count:number; unavailable_count:number; start_path:string; max_pages:number;
}};
type Props = {
  token:string;
  projectId:string;
  environmentId:string;
  initialSessionId?:string;
  onSelectSession?:(sessionId:string)=>void;
};
const reasons:Record<StopReason,string>={frontier_exhausted:"Discovered frontier exhausted",page_limit:"Page limit reached",deadline:"Time limit reached"};
const timestamp=(value:string)=>new Date(value).toLocaleString();

function summaryFromDetail(detail:Detail):Summary{
  return {
    session_id:detail.session_id,
    target_id:detail.target_id,
    project_id:detail.project_id,
    environment_id:detail.environment_id,
    origin:detail.origin,
    source_kind:detail.source_kind,
    imported_at:detail.imported_at,
    report_sha256:detail.report_sha256,
    stop_reason:detail.report.stop_reason,
    observed_count:detail.report.observed_count,
    unavailable_count:detail.report.unavailable_count,
  };
}

function validateDetail(result:Detail,projectId:string,environmentId:string,sessionId:string,expected?:Summary):void{
  if(result.session_id!==sessionId||result.project_id!==projectId||
     result.environment_id!==environmentId||
     result.source_kind!=="controlled_fixture"||result.report.source_kind!=="controlled_fixture"||
     result.report.version!=="static-observations-v1"||result.report.classification!=="observations_only"){
    throw new Error("Unexpected report identity or format");
  }
  if(expected&&(result.target_id!==expected.target_id||result.origin!==expected.origin||result.report_sha256!==expected.report_sha256)){
    throw new Error("Unexpected report identity or format");
  }
}

async function read<T>(token:string,url:string,signal:AbortSignal):Promise<T>{
  const response=await fetch(url,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal});
  if(!response.ok)throw await toApiError(response);
  return response.json() as Promise<T>;
}
function message(error:unknown){return errorText(error,"Report request failed.");}

function ObservationDetail({token,base,summary,preloaded}:{token:string;base:string;summary:Summary;preloaded?:Detail|null}){
  const [detail,setDetail]=useState<Detail|null>(preloaded&&preloaded.session_id===summary.session_id?preloaded:null),[error,setError]=useState(""),[attempt,setAttempt]=useState(0);
  useEffect(()=>{
    if(attempt===0&&preloaded&&preloaded.session_id===summary.session_id&&preloaded.report_sha256===summary.report_sha256){
      setDetail(preloaded);setError("");
      return;
    }
    const controller=new AbortController();
    setDetail(null);setError("");
    read<Detail>(token,base+"/"+encodeURIComponent(summary.session_id),controller.signal).then(result=>{
      if(controller.signal.aborted)return;
      validateDetail(result,summary.project_id,summary.environment_id,summary.session_id,summary);
      setDetail(result);
    }).catch(error=>{if(!controller.signal.aborted)setError(message(error));});
    return()=>controller.abort();
  },[token,base,summary.session_id,summary.project_id,summary.environment_id,summary.target_id,summary.origin,summary.report_sha256,attempt,preloaded]);
  if(error)return <section className="panel"><p role="alert" className="error">{error}</p><button onClick={()=>setAttempt(n=>n+1)}>Retry observation report</button></section>;
  if(!detail)return <section className="panel" role="status">Loading observations…</section>;
  const report=detail.report;
  function download(){
    if(!detail)return;
    const url=URL.createObjectURL(new Blob([JSON.stringify(detail,null,2)],{type:"application/json"}));
    const anchor=document.createElement("a");
    anchor.href=url;anchor.download="qaforge-static-"+detail.session_id+".json";
    document.body.appendChild(anchor);anchor.click();anchor.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <div className="static-report-detail" data-testid="static-report-detail"
    data-session-id={detail.session_id} data-report-sha256={detail.report_sha256}>
    <div className="metrics"><div><span>Pages observed</span><strong data-testid="static-observed-count">{report.observed_count}</strong></div><div><span>Unavailable pages</span><strong>{report.unavailable_count}</strong></div><div><span>Requests consumed</span><strong>{report.requests_used}</strong></div></div>
    <section className="panel"><div className="section-head"><div><h2>Static observation report</h2><p className="mono">{detail.origin}</p></div><button onClick={download}>Download observations JSON</button></div>
      <p className="notice">Controlled fixture · Observations only. HTTP statuses are not confirmed defects. No application-wide coverage claim.</p>
      <dl className="settings-limits"><div><dt>Stop reason</dt><dd>{reasons[report.stop_reason]}</dd></div><div><dt>Start route</dt><dd className="mono">{report.start_path}</dd></div><div><dt>Page limit</dt><dd>{report.max_pages}</dd></div><div><dt>Saved</dt><dd>{timestamp(detail.imported_at)}</dd></div></dl>
      <div className="table-scroll"><table aria-label="Observed pages"><thead><tr><th>Path</th><th>HTTP status</th><th>Observation</th><th>Link scan</th></tr></thead><tbody>
      {report.states.map(state=><tr key={state.path}><td className="mono">{state.path}</td><td><HttpStatusBadge status={state.http_status} observationOnly/></td><td>{state.outcome==="observed"?"Observed":"Unavailable"}</td><td>{state.outcome==="unavailable"?"Not observed":state.links_truncated?"Truncated":"Within scan limit"}</td></tr>)}
      {!report.states.length&&<tr><td colSpan={4}>No page observations recorded.</td></tr>}
      </tbody></table></div>
    </section>
    <section className="panel"><h2>Observed links</h2><p className="muted">Discovered exact routes, not verified clicks. A destination may not have been visited.</p>
      <div className="table-scroll"><table aria-label="Observed links"><thead><tr><th>From</th><th>To</th></tr></thead><tbody>{report.observed_links.map(([from,to])=><tr key={JSON.stringify([from,to])}><td className="mono">{from}</td><td className="mono">{to}</td></tr>)}{!report.observed_links.length&&<tr><td colSpan={2}>No allowed links observed.</td></tr>}</tbody></table></div>
      <details className="technical-records"><summary>Report identity</summary><dl className="settings-limits"><div><dt>Session</dt><dd className="mono">{detail.session_id}</dd></div><div><dt>Target policy</dt><dd className="mono">{detail.target_id}</dd></div><div><dt>Stored SHA-256</dt><dd className="mono" data-testid="static-report-digest">{detail.report_sha256}</dd></div></dl></details>
    </section>
  </div>;
}


type Comparison = {
  schema:"static-comparison-v1"; classification:"comparison_only"; source_kind:"controlled_fixture";
  project_id:string; environment_id:string; origin:string;
  baseline:{session_id:string;report_sha256:string;stop_reason:StopReason;requests_used:number};
  candidate:{session_id:string;report_sha256:string;stop_reason:StopReason;requests_used:number};
  status_changes:number; incomparable_pages:number; link_changes:number;
  pages:{path:string;baseline:Observation|null;candidate:Observation|null;
    status_comparison:"same_status"|"status_changed"|"not_comparable";
    links_comparable:boolean;baseline_only_links:string[];candidate_only_links:string[]}[];
};
const comparisonLabels={same_status:"Same HTTP status",status_changed:"HTTP status changed",not_comparable:"Not comparable"};
const renderObservedStatus=(value:Observation|null)=>value===null?<HttpStatusBadge status={null} fallback="Not observed" observationOnly/>:value.outcome==="unavailable"?<span className="http-badge http-none">Unavailable</span>:<HttpStatusBadge status={value.http_status} observationOnly/>;

function CompareObservations({token,base,candidate,items}:{token:string;base:string;candidate:Summary;items:Summary[]}){
  const [baselineId,setBaselineId]=useState(""),[result,setResult]=useState<Comparison|null>(null),[error,setError]=useState("");
  const baseline=items.find(item=>item.session_id===baselineId);
  useEffect(()=>{
    const controller=new AbortController();
    setResult(null);setError("");
    if(!baseline)return()=>controller.abort();
    const query=new URLSearchParams({baseline_id:baseline.session_id,candidate_id:candidate.session_id});
    read<Comparison>(token,base+"/compare?"+query,controller.signal).then(data=>{
      if(controller.signal.aborted)return;
      if(data.schema!=="static-comparison-v1"||data.classification!=="comparison_only"||
         data.source_kind!=="controlled_fixture"||data.project_id!==candidate.project_id||
         data.environment_id!==candidate.environment_id||data.origin!==candidate.origin||
         data.baseline.session_id!==baseline.session_id||data.baseline.report_sha256!==baseline.report_sha256||
         data.candidate.session_id!==candidate.session_id||data.candidate.report_sha256!==candidate.report_sha256){
        throw new Error("Unexpected comparison identity");
      }
      setResult(data);
    }).catch(err=>{if(!controller.signal.aborted)setError(message(err));});
    return()=>controller.abort();
  },[token,base,baseline,candidate]);
  const alternatives=items.filter(item=>item.session_id!==candidate.session_id&&item.origin===candidate.origin);
  const current=result&&result.baseline.session_id===baselineId?result:null;
  return <section className="panel" data-testid="static-comparison">
    <h2>Compare observations</h2>
    <p className="muted">Compare the selected candidate with another saved report from this environment. Identical scope and budgets are required. Changes are observations, not confirmed regressions or fixes.</p>
    {!alternatives.length?<p>No other report for this origin is available.</p>:<label className="filter-label">Baseline observation report<select aria-label="Baseline observation report" value={baselineId} onChange={event=>{setBaselineId(event.target.value);setResult(null);setError("");}}>
      <option value="">Choose a baseline</option>{alternatives.map(item=><option key={item.session_id} value={item.session_id}>{timestamp(item.imported_at)} · {item.session_id.slice(0,8)}</option>)}
    </select></label>}
    {error?<p role="alert" className="error">{error}</p>:baseline&&!current?<p role="status">Comparing saved observations…</p>:null}
    {current&&<>
      <div className="metrics"><div><span>HTTP status changes</span><strong data-testid="static-status-changes">{current.status_changes}</strong></div><div><span>Incomparable pages</span><strong>{current.incomparable_pages}</strong></div><div><span>Observed link differences</span><strong>{current.link_changes}</strong></div></div>
      <p className="muted">A missing page or truncated link scan is not evidence that a defect or link disappeared.</p>
      <div className="table-scroll"><table aria-label="Observation comparison"><thead><tr><th>Path</th><th>Baseline</th><th>Candidate</th><th>Comparison</th><th>Observed link differences</th></tr></thead><tbody>
        {current.pages.map(page=><tr key={page.path}><td className="mono">{page.path}</td><td>{renderObservedStatus(page.baseline)}</td><td>{renderObservedStatus(page.candidate)}</td><td>{comparisonLabels[page.status_comparison]}</td><td>{!page.links_comparable?"Not comparable":<>
          {page.baseline_only_links.map(link=><div key={"before:"+link}>Baseline only: <span className="mono">{link}</span></div>)}
          {page.candidate_only_links.map(link=><div key={"after:"+link}>Candidate only: <span className="mono">{link}</span></div>)}
          {!page.baseline_only_links.length&&!page.candidate_only_links.length?"No observed difference":null}
        </>}</td></tr>)}
        {!current.pages.length&&<tr><td colSpan={5}>Neither report contains page observations.</td></tr>}
      </tbody></table></div>
    </>}
  </section>;
}

export function StaticReports({token,projectId,environmentId,initialSessionId,onSelectSession}:Props){
  const [items,setItems]=useState<Summary[]|null>(null),[selected,setSelected]=useState(initialSessionId??""),[error,setError]=useState(""),[revision,setRevision]=useState(0);
  const [directDetail,setDirectDetail]=useState<Detail|null>(null),[directLoading,setDirectLoading]=useState(false),[directError,setDirectError]=useState("");
  const base="/api/v1/projects/"+encodeURIComponent(projectId)+"/environments/"+encodeURIComponent(environmentId)+"/static-reports";
  useEffect(()=>{
    if(initialSessionId)setSelected(initialSessionId);
  },[initialSessionId]);
  useEffect(()=>{
    const controller=new AbortController();
    setItems(null);setError("");setDirectDetail(null);setDirectError("");setDirectLoading(false);
    if(environmentId==="all")return()=>controller.abort();
    read<{items:Summary[]}>(token,base+"?limit=50",controller.signal).then(result=>{
      if(controller.signal.aborted)return;
      if(result.items.some(item=>item.project_id!==projectId||item.environment_id!==environmentId||item.source_kind!=="controlled_fixture")){
        throw new Error("Unexpected report scope or source");
      }
      setItems(result.items);
    }).catch(error=>{if(!controller.signal.aborted)setError(message(error));});
    return()=>controller.abort();
  },[token,base,projectId,environmentId,revision]);

  const inList=items?.find(item=>item.session_id===selected)??null;
  const needsDirect=items!==null&&selected!==""&&inList===null;

  useEffect(()=>{
    if(!needsDirect){
      setDirectDetail(null);setDirectError("");setDirectLoading(false);
      return;
    }
    const controller=new AbortController();
    setDirectDetail(null);setDirectError("");setDirectLoading(true);
    read<Detail>(token,base+"/"+encodeURIComponent(selected),controller.signal).then(result=>{
      if(controller.signal.aborted)return;
      validateDetail(result,projectId,environmentId,selected);
      setDirectDetail(result);setDirectLoading(false);
    }).catch(err=>{
      if(!controller.signal.aborted){
        setDirectError(message(err));setDirectLoading(false);
      }
    });
    return()=>controller.abort();
  },[token,base,projectId,environmentId,selected,needsDirect,revision]);

  if(environmentId==="all")return <section className="panel empty"><h2>Select a specific environment</h2><p>Static observation reports are scoped to one environment.</p></section>;
  const directSummary=directDetail&&directDetail.session_id===selected?summaryFromDetail(directDetail):null;
  // Never substitute another report when a specific session was explicitly requested.
  const summary=selected?(inList??directSummary):(items?.[0]??null);
  const allOptions=directSummary&&items?[directSummary,...items]:(items??[]);
  function chooseSession(nextId:string){
    setSelected(nextId);
    onSelectSession?.(nextId);
  }
  return <div className="static-reports" data-testid="static-reports">
    <section className="panel report-toolbar"><div><h2>Static observations</h2><p className="muted">Recent persisted observations (up to 50). Controlled fixtures only; external execution remains disabled.</p>
      {error?<p role="alert" className="error">{error}</p>:items===null?<p role="status">Loading static reports…</p>:allOptions.length===0&&!selected?<p className="empty" data-testid="static-reports-empty">No static observation reports in this environment.</p>:allOptions.length>0&&<label className="filter-label">Observation report<select aria-label="Observation report" value={summary?.session_id??""} onChange={event=>chooseSession(event.target.value)}>{!summary&&selected&&<option value="">Requested session unavailable</option>}{allOptions.map(item=><option key={item.session_id} value={item.session_id}>{item.origin} · {timestamp(item.imported_at)} · {item.session_id.slice(0,8)}</option>)}</select></label>}
    </div><button onClick={()=>{setItems(null);setDirectDetail(null);setDirectError("");setError("");setRevision(n=>n+1)}}>Refresh observations</button></section>
    {directLoading&&!error&&<section className="panel" role="status">Loading requested observation report…</section>}
    {directError&&!error&&<section className="panel" data-testid="static-report-missing"><p role="alert" className="error">Requested static observation report could not be loaded for this environment. {directError}</p>{items&&items.length>0&&<button type="button" onClick={()=>chooseSession(items[0].session_id)}>View latest report in this environment</button>}</section>}
    {/* The detail and comparison are siblings: never give both the same
        key. Duplicate keys can retain an obsolete detail on report switches. */}
    {summary&&!error&&!directError&&<ObservationDetail key={"detail/"+summary.session_id+"/"+revision} token={token} base={base} summary={summary} preloaded={directDetail}/>}
    {summary&&items&&!error&&!directError&&<CompareObservations key={"comparison/"+summary.session_id+"/"+revision} token={token} base={base} candidate={summary} items={allOptions}/>}
  </div>;
}
