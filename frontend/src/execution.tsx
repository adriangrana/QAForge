import { useEffect, useRef, useState } from "react";

type LifecycleEvent = {sequence:number;status:string;reason:string;occurred_at:string};
export type ActivityEvent = {sequence:number;kind:string;url:string|null;http_status:number|null;attempt:number|null;actions:number;status:string|null;received_at:string};

const names:Record<string,string> = {
  navigation_started:"Navigating", navigation_verified:"Navigation verified",
  state_discovered:"State discovered", anomaly_detected:"Anomaly detected",
  semantic_action_started:"Opening dialog", semantic_action_verified:"Dialog opened (same URL)",
  replay_started:"Reproduction started", replay_observed:"Reproduction observed",
  finding_confirmed:"Finding confirmed", finding_diverged:"Finding diverged",
  form_case_started:"Form case started", form_submitted:"Form response observed",
  form_finding_confirmed:"Form defect confirmed", run_finished:"Browser run finished"
};
const statuses:Record<string,string> = {queued:"Queued",running:"Running",cancelling:"Cancelling",completed:"Completed",failed:"Failed",cancelled:"Cancelled",budget_exhausted:"Budget exhausted"};
const label=(s:string)=>statuses[s]??s;
const timestamp=(s:string)=>new Date(s).toLocaleString();
const clock=(s:string)=>new Date(s).toLocaleTimeString();
const terminal=(s:string|null)=>s!==null&&["completed","failed","cancelled","budget_exhausted"].includes(s);
const path=(url:string|null)=>url?url.replace(/^http:\/\/qaforge-demo\.invalid/,"")||"/":"";
function Symbol({kind}:{kind:string}) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {kind==="done"?<path d="m5 12 4 4L19 6"/>:kind==="error"?<><path d="M12 6v7"/><path d="M12 17h.01"/></>:kind==="clock"?<><circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/></>:kind==="replay"?<><path d="M4 10a8 8 0 1 1 2 7M4 4v6h6"/></>:kind==="form"?<><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/></>:kind==="navigate"?<><circle cx="12" cy="12" r="9"/><path d="m16 8-2 6-6 2 2-6 6-2z"/></>:kind==="stop"?<rect x="6" y="6" width="12" height="12" rx="2"/>:<path d="m9 6 9 6-9 6z"/>}
  </svg>
}

export function LifecyclePipeline({events,status}:{events:LifecycleEvent[];status:string|null}) {
  const [picked,setPicked]=useState<number|null>(null);
  const selected=events.find(e=>e.sequence===picked)??events[events.length-1];
  const result=terminal(status);
  // Actual lifecycle records are authoritative. Never insert an unobserved running event.
  const steps=[...events.map(e=>({key:String(e.sequence),event:e,title:label(e.status)})),
    ...(!result&&events.length?[{key:"pending",event:null,title:"Outcome"}]:[])];
  return <section className="panel execution-panel" data-testid="events">
    <div className="section-head"><div><h2>Run progress</h2><p className="muted">Persisted lifecycle · select a stage to inspect its record</p></div>{status&&<span className={"badge "+status}>{label(status)}</span>}</div>
    {!events.length?<p className="empty" role="status">Waiting for lifecycle events…</p>:<>
      <div className="lifecycle-pipeline" aria-label="Run lifecycle">
        {steps.map((s,i)=>{
          const e=s.event, latest=e?.sequence===events[events.length-1]?.sequence;
          const tone=!e?"waiting":e.status==="failed"?"error":e.status==="cancelled"?"stopped":latest&&!result?"current":"done";
          return <div key={s.key} className="lifecycle-step">
            {i>0&&<span className="lifecycle-connector" aria-hidden="true"/>}
            {e?<button className={"stage-node "+tone} aria-pressed={selected?.sequence===e.sequence} onClick={()=>setPicked(e.sequence)} data-testid="lifecycle-node">
              <span className="stage-symbol"><Symbol kind={tone==="error"?"error":tone==="stopped"?"stop":tone==="current"?"clock":"done"}/></span>
              <strong>{s.title}</strong><small>{clock(e.occurred_at)}</small>
            </button>:<div className="stage-node waiting"><span className="stage-symbol"><Symbol kind="clock"/></span><strong>Outcome</strong><small>Not recorded</small></div>}
          </div>
        })}
      </div>
      {selected&&<div className="stage-output" data-testid="lifecycle-output"><div><span className="field-caption">SELECTED STAGE</span><strong>{label(selected.status)}</strong></div><div><span className="field-caption">EVENT</span><code>{selected.reason}</code></div><div><span className="field-caption">RECORDED AT</span><span>{timestamp(selected.occurred_at)}</span></div></div>}
    </>}
    <details className="technical-records"><summary>Lifecycle records ({events.length})</summary><div className="table-scroll"><table><thead><tr><th>#</th><th>Status</th><th>Reason</th><th>Recorded at</th></tr></thead><tbody>{events.map(e=><tr key={e.sequence}><td>{e.sequence}</td><td>{label(e.status)}</td><td className="mono">{e.reason}</td><td>{timestamp(e.occurred_at)}</td></tr>)}</tbody></table></div></details>
  </section>
}

type TraceNode={id:number;events:ActivityEvent[];kind:string;title:string;url:string|null};
const starts=new Set(["navigation_started","replay_started","form_case_started","semantic_action_started","run_finished"]);
function nodesFrom(items:ActivityEvent[]):TraceNode[] {
  const nodes:TraceNode[]=[];
  for(const event of items) {
    // Each observed operation opening starts a node. Other events attach only
    // chronologically, not as inferred parent/child relationships.
    if(!nodes.length||starts.has(event.kind)) {
      nodes.push({id:event.sequence,events:[event],kind:event.kind,
        title:event.kind==="navigation_started"?"Navigation":event.kind==="replay_started"?"Replay attempt":event.kind==="form_case_started"?"Form submission":event.kind==="semantic_action_started"?"Open dialog":names[event.kind]??event.kind,url:event.url});
    }else nodes[nodes.length-1].events.push(event);
  }
  return nodes;
}
function nodeTone(node:TraceNode) {
  if(node.events.some(e=>e.kind==="finding_confirmed"||e.kind==="form_finding_confirmed"||e.kind==="anomaly_detected"||e.status==="failed"||e.status==="budget_exhausted"))return "error";
  if(node.events.some(e=>e.kind==="finding_diverged"))return "warning";
  if(node.events.some(e=>e.status==="cancelled"))return "stopped";
  // A 400 or 409 form response can be expected, not a defect.
  return "observed";
}
function nodeIcon(node:TraceNode) {
  return node.kind==="navigation_started"?"navigate":node.kind==="replay_started"?"replay":node.kind==="form_case_started"?"form":node.kind==="semantic_action_started"?"form":node.kind==="run_finished"?"done":"clock";
}

export function ExecutionPipeline({items,status,loaded,error,onInspectResults}:{items:ActivityEvent[];status:string|null;loaded:boolean;error:string;onInspectResults?:()=>void}) {
  const nodes=nodesFrom(items),latest=nodes[nodes.length-1];
  const [picked,setPicked]=useState<number|null>(null);
  const [filter,setFilter]=useState<"all"|"signals">("all");
  const rail=useRef<HTMLDivElement>(null);
  const follow=picked===null;
  const selected=nodes.find(n=>n.id===picked)??latest;
  const lastEvent=items[items.length-1];
  const live=status==="running"||status==="cancelling";
  const signals=items.filter(e=>["anomaly_detected","finding_confirmed","finding_diverged","form_finding_confirmed"].includes(e.kind));
  const selectedIndex=nodes.findIndex(n=>n.id===selected?.id);
  const firstSignal=nodes.find(n=>n.events.some(e=>signals.includes(e)));
  function selectNode(id:number) {
    setPicked(id);
    const el=rail.current;
    const button=el?.querySelector<HTMLButtonElement>('[data-sequence="'+id+'"]');
    if(el&&button) {
      const railRect=el.getBoundingClientRect(),nodeRect=button.getBoundingClientRect();
      if(nodeRect.left<railRect.left||nodeRect.right>railRect.right)el.scrollLeft+=nodeRect.left-railRect.left-12;
    }
  }
  useEffect(()=>{
    const el=rail.current;
    if(follow&&el)el.scrollLeft=el.scrollWidth;
  },[follow,items.length]);
  return <section className="panel execution-panel" data-testid="robot-activity">
    <div className="section-head"><div><h2>Execution flow</h2><p className="muted">Observed operations, in recorded order. Select a node to inspect its output.</p></div><span className="badge">{items.length} events</span></div>
    {error&&<p role="alert" className="error">{error} · Retrying</p>}
    {!items.length?<p className="empty">{loaded?"No recorded browser activity yet. Older jobs may not have telemetry.":"Loading activity…"}</p>:<>
      <div className="trace-summary"><div><span className="field-caption">ACTIONS OBSERVED</span><strong>{lastEvent.actions}</strong></div><div><span className="field-caption">SIGNAL EVENTS</span><strong>{signals.length}</strong></div><div><span className="field-caption">LATEST OBSERVATION</span><strong>{names[lastEvent.kind]??lastEvent.kind}</strong><small>{clock(lastEvent.received_at)}</small></div></div>
      <div className="trace-toolbar"><span className="muted">{nodes.length} recorded steps · {live?"receiving activity":"recorded history"}</span><div className="controls trace-controls"><button disabled={selectedIndex<=0} onClick={()=>selectNode(nodes[selectedIndex-1].id)}>Previous</button><button disabled={selectedIndex<0||selectedIndex>=nodes.length-1} onClick={()=>selectNode(nodes[selectedIndex+1].id)}>Next</button>{firstSignal&&<button onClick={()=>selectNode(firstSignal.id)}>First signal</button>}<button aria-pressed={follow} onClick={()=>setPicked(null)}>Follow latest</button></div></div>
      <div className="trace-rail" ref={rail} aria-label="Execution steps" tabIndex={0}>
        {nodes.map((node,i)=>{
          const last=node.events[node.events.length-1], response=[...node.events].reverse().find(e=>e.http_status!==null);
          const tone=nodeTone(node),current=live&&node.id===latest.id&&!terminal(lastEvent.status);
          return <div className="trace-step" key={node.id}>{i>0&&<span className="trace-connector" aria-hidden="true"/>}
            <button data-testid="trace-node" data-sequence={node.id} className={"trace-node "+tone+(current?" latest":"")} aria-pressed={selected?.id===node.id} onClick={()=>selectNode(node.id)}>
              <div className="trace-node-top"><span className="trace-symbol"><Symbol kind={nodeIcon(node)}/></span><small>#{node.id}</small></div>
              <strong>{node.title}</strong><span className="trace-path">{node.url?path(node.url):last.status?label(last.status):"—"}</span>
              <div className="trace-node-bottom">{response?<span className="badge">HTTP {response.http_status}</span>:<small>{node.events.length} event{node.events.length===1?"":"s"}</small>}{current&&<span className="latest-dot" title="Latest received operation"/>}</div>
            </button></div>
        })}
      </div>
      <p className="trace-note">Latest received is not a guaranteed live browser position. Events are delivered in batches; there is no estimated completion percentage.</p>
      {selected&&<div className="node-output" data-testid="trace-output">
        <div className="section-head"><div><span className="field-caption">NODE OUTPUT · #{selected.id}</span><h3>{selected.title}</h3></div><span className="badge">{selected.events.length} events</span></div>
        <dl className="node-facts"><div><dt>Target</dt><dd className="mono">{selected.url??"—"}</dd></div><div><dt>Action counter</dt><dd>{selected.events[0].actions} → {selected.events[selected.events.length-1].actions}</dd></div><div><dt>First received</dt><dd>{timestamp(selected.events[0].received_at)}</dd></div><div><dt>Last received</dt><dd>{timestamp(selected.events[selected.events.length-1].received_at)}</dd></div></dl>
        {onInspectResults&&selected.events.some(e=>["anomaly_detected","finding_confirmed","finding_diverged","form_finding_confirmed","replay_observed","form_submitted"].includes(e.kind))&&<div className="node-link"><button onClick={onInspectResults}>Inspect run results</button><small>Open the recorded run results and evidence.</small></div>}
        <div className="node-events">{selected.events.map(e=><div className="node-event" key={e.sequence}><span className="event-index">#{e.sequence}</span><div><strong>{names[e.kind]??e.kind}</strong>{e.url&&<div className="mono muted">{e.url}</div>}<small>{timestamp(e.received_at)} · {e.actions} actions{e.attempt!==null?" · attempt "+e.attempt+"/2":""}</small></div>{e.http_status!==null&&<span className="badge">HTTP {e.http_status}</span>}{e.status&&<span className={"badge "+e.status}>{label(e.status)}</span>}</div>)}</div>
      </div>}
      <details className="technical-records"><summary>Activity stream ({items.length} events)</summary><div className="trace-toolbar"><span className="muted">Chronological browser event records</span><label>Show <select value={filter} onChange={e=>setFilter(e.target.value as typeof filter)}><option value="all">All events</option><option value="signals">Signal events</option></select></label></div><div className="table-scroll activity-table"><table><thead><tr><th>#</th><th>Event</th><th>Target</th><th>Response</th><th>Actions</th><th>Received</th></tr></thead><tbody>{(filter==="all"?items:signals).map(e=><tr key={e.sequence}><td>{e.sequence}</td><td>{names[e.kind]??e.kind}{e.attempt!==null?" · "+e.attempt+"/2":""}</td><td className="mono">{path(e.url)||"—"}</td><td>{e.http_status!==null?"HTTP "+e.http_status:e.status?label(e.status):"—"}</td><td>{e.actions}</td><td>{clock(e.received_at)}</td></tr>)}</tbody></table></div></details>
    </>}
  </section>
}
