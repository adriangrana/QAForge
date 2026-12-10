import { useEffect, useState } from "react";
import { errorText, HttpStatusBadge, humanizeEnum, plural, toApiError } from "./ui";

type Occurrence = {run_id:string;environment_id:string;imported_at:string};
type Observation = Occurrence & {state_id:string;http_status:number;signals:string[]};
type LogicalState = {id:string;url:string;heading:string;semantic:{kind:string;id:string;open:boolean}|null;observations:Observation[]};
type LogicalEdge = {id:string;from:string;to:string;kind:string;action:{kind:string}|null;observations:Occurrence[]};
type Finding = {id:string;oracle:string;http_status:number;occurrences:(Occurrence & {source_id:string})[]} & (
  {kind:"navigation";url:string;actual:string[]} | {kind:"form";case_id:string;expected_status:number}
);
type Insights = {schema:string;project_id:string;environment_id:string|null;window_limit:number;reports_included:number;truncated:boolean;states:LogicalState[];transitions:LogicalEdge[];findings:Finding[]};
type Props = {token:string;projectId:string;environmentId:string;page:"explorer"|"findings";loaded:boolean;runsSignature:string;environments:{id:string;name:string}[];onOpen:(id:string)=>void};
const date = (value:string) => new Date(value).toLocaleString();
const short = (value:string) => value.slice(0,8);
const uniqueRuns = (items:Occurrence[]) => new Set(items.map(o=>o.run_id)).size;

function Occurrences({items,environmentName,onOpen}:{items:Occurrence[];environmentName:(id:string)=>string;onOpen:(id:string)=>void}) {
  return <div className="table-scroll"><table><thead><tr><th>Report</th><th>Environment</th><th>Imported</th><th>Source</th></tr></thead><tbody>
    {items.map(o=><tr key={o.run_id}><td className="mono">{short(o.run_id)}</td><td>{environmentName(o.environment_id)}</td><td>{date(o.imported_at)}</td><td><button data-source-run={o.run_id} onClick={()=>onOpen(o.run_id)}>Open source run</button></td></tr>)}
  </tbody></table></div>;
}

function AccumulatedGraph({data,environmentName,onOpen}:{data:Insights;environmentName:(id:string)=>string;onOpen:(id:string)=>void}) {
  const [selected,setSelected]=useState<string|null>(null);
  const states=data.states;
  const active=states.find(s=>s.id===selected);
  const base=states.filter(s=>!s.semantic);
  const semantic=states.filter(s=>s.semantic);
  const positions=new Map(base.map((s,i)=>[s.id,{x:i===0?300:100+(i-1)*200,y:i===0?60:230}]));
  semantic.forEach((s,i)=>{const parent=data.transitions.find(e=>e.to===s.id&&e.kind==="verified_semantic_click");const p=parent?positions.get(parent.from):undefined;positions.set(s.id,{x:p?.x??300,y:380+i*100})});
  const height=semantic.length?450+(semantic.length-1)*100:300;
  const neighbors=active?data.transitions.filter(e=>e.from===active.id||e.to===active.id):data.transitions;
  return <section className="panel" data-testid="aggregate-graph"><div className="section-head"><div><h2>Accumulated state graph</h2><p className="muted">Logical fixture states grouped by URL and semantic state. Every edge retains its observed source runs; a union is not a verified end-to-end path.</p></div><button onClick={()=>setSelected(null)}>Reset selection</button></div>
    <svg viewBox={"0 0 600 "+height} className={"graph-svg"+(semantic.length?" semantic-graph":"")} role="group" aria-label="Accumulated navigation graph">
      <defs><marker id="aggregate-state-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 L10 5 L0 10z" className="edge-arrow"/></marker></defs>
      {data.transitions.map(e=>{
        const a=positions.get(e.from),b=positions.get(e.to);if(!a||!b)return null;
        const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy);if(!len)return null;
        const ux=dx/len,uy=dy/len,nx=-uy,ny=ux;
        const offset=data.transitions.some(t=>t.from===e.to&&t.to===e.from)?12:0;
        const inset=(Math.min(76/Math.max(Math.abs(ux),0.001),30/Math.max(Math.abs(uy),0.001)))+7;
        return <line key={e.id} x1={a.x+ux*inset+nx*offset} y1={a.y+uy*inset+ny*offset} x2={b.x-ux*inset+nx*offset} y2={b.y-uy*inset+ny*offset} markerEnd="url(#aggregate-state-arrow)" className={"graph-edge "+(e.kind==="verified_semantic_click"?"semantic-edge ":"")+(active&&!neighbors.includes(e)?"dim":"")}/>;
      })}
      {states.map(s=>{const p=positions.get(s.id)!;return <g key={s.id} role="button" tabIndex={0} aria-label={"Inspect "+s.heading} aria-pressed={selected===s.id} onClick={()=>setSelected(s.id)} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();setSelected(s.id)}}} className={"graph-node "+(s.semantic?"semantic-node ":"")+(selected===s.id?"active":"")}>
        <rect x={p.x-76} y={p.y-30} width={152} height={60} rx={10}/><text x={p.x} y={p.y-5} textAnchor="middle">{s.heading}</text><text x={p.x} y={p.y+15} textAnchor="middle" className="graph-sub">{plural(uniqueRuns(s.observations),"report")}{s.semantic?" · dialog":""}</text>
      </g>})}
    </svg>
    {active&&<div className="node selected-node" data-testid="aggregate-state-detail"><b>{active.heading} · {active.semantic?"In-page state":"Navigation state"}</b><small>{active.url}</small><p>Observed in {plural(uniqueRuns(active.observations),"report")} · HTTP {Array.from(new Set(active.observations.map(o=>o.http_status))).sort((a,b)=>a-b).join(" / ")} · {plural(neighbors.length,"connected transition")}</p><div className="table-scroll"><table><thead><tr><th>Report</th><th>Environment</th><th>HTTP</th><th>Signals</th><th>Source</th></tr></thead><tbody>
      {active.observations.map(o=><tr key={o.run_id+o.state_id}><td className="mono">{short(o.run_id)}</td><td>{environmentName(o.environment_id)}</td><td><HttpStatusBadge status={o.http_status}/></td><td>{o.signals.join(" · ")||"None recorded"}</td><td><button data-source-run={o.run_id} onClick={()=>onOpen(o.run_id)}>Open source run</button></td></tr>)}
    </tbody></table></div></div>}
    <div className="table-scroll"><table><thead><tr><th>From</th><th>To</th><th>Action</th><th>Observed reports</th></tr></thead><tbody>{neighbors.map(e=><tr key={e.id}><td>{states.find(s=>s.id===e.from)?.heading}</td><td>{states.find(s=>s.id===e.to)?.heading}</td><td>{humanizeEnum(e.kind)}</td><td><details><summary>{plural(uniqueRuns(e.observations),"report")}</summary><Occurrences items={e.observations} environmentName={environmentName} onOpen={onOpen}/></details></td></tr>)}</tbody></table></div>
  </section>;
}

export function ProjectInsights({token,projectId,environmentId,page,loaded,runsSignature,environments,onOpen}:Props) {
  const [data,setData]=useState<Insights|null>(null),[error,setError]=useState(""),[retry,setRetry]=useState(0);
  useEffect(()=>{
    if(!loaded)return;
    const c=new AbortController();
    setError("");
    const path="/api/v1/projects/"+encodeURIComponent(projectId)+"/insights"+(environmentId==="all"?"":"?environment_id="+encodeURIComponent(environmentId));
    fetch(path,{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:c.signal})
      .then(async r=>{if(!r.ok)throw await toApiError(r);return await r.json() as Insights})
      .then(result=>{if(c.signal.aborted)return;if(result.schema!=="fixture-insights-v1"||result.project_id!==projectId||result.environment_id!==(environmentId==="all"?null:environmentId))throw new Error("Unexpected insights identity");setData(result)})
      .catch(e=>{if(!c.signal.aborted)setError(errorText(e,"Project insights unavailable. Retry."))});
    return()=>c.abort();
  },[token,projectId,environmentId,loaded,runsSignature,retry]);
  const environmentName=(id:string)=>environments.find(e=>e.id===id)?.name??short(id);
  if(error)return <section className="panel error" role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>Retry</button></section>;
  if(!loaded||!data)return <section className="panel" role="status">Loading accumulated results...</section>;
  if(!data.reports_included)return <section className="panel empty"><h2>No completed reports</h2><p>Run a fixture exploration to populate this workspace.</p></section>;
  return <div data-testid="project-insights">
    <section className="panel"><div className="section-head"><div><h2>Observation window</h2><p className="muted">{plural(data.reports_included,"persisted full report")} · latest {data.window_limit} maximum · {environmentId==="all"?"All environments":environmentName(environmentId)}. {data.truncated?"Older reports are excluded.":"All available reports in this scope are included."}</p></div></div><p className="muted">Synthetic fixture only. Findings are historical confirmed observations, not current open/resolved status. A clean run does not close a finding; no lifetime coverage or cross-environment replay is inferred.</p></section>
    <div className="metrics"><div><span>Logical states</span><strong data-testid="aggregate-state-count">{data.states.length}</strong></div><div><span>Observed transitions</span><strong data-testid="aggregate-transition-count">{data.transitions.length}</strong></div><div><span>Distinct confirmed findings</span><strong data-testid="aggregate-finding-count">{data.findings.length}</strong></div></div>
    {page==="explorer"?<AccumulatedGraph data={data} environmentName={environmentName} onOpen={onOpen}/>:<section className="panel"><h2>Consolidated findings</h2>{!data.findings.length&&<p>No confirmed findings in the observation window.</p>}{data.findings.map(f=><article className="finding" key={f.id} data-testid="finding-group"><span className="badge completed">Confirmed in source reports</span><h3>{f.kind==="navigation"?f.actual.join(" · "):"Form contract violation · "+f.case_id}</h3><p className="mono">{f.kind==="navigation"?f.url:f.oracle}</p>{f.kind==="form"&&<p>Expected HTTP {f.expected_status} · observed HTTP {f.http_status}</p>}<p data-testid="occurrence-count">{plural(uniqueRuns(f.occurrences),"report")} · {plural(new Set(f.occurrences.map(o=>o.environment_id)).size,"environment")}</p><p className="muted">First in window: {date(f.occurrences[f.occurrences.length-1].imported_at)} · last: {date(f.occurrences[0].imported_at)}</p><details><summary>Occurrence history and source runs</summary><Occurrences items={f.occurrences} environmentName={environmentName} onOpen={onOpen}/></details></article>)}</section>}
  </div>;
}
