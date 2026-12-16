import {lazy,Suspense,useEffect,useMemo,useRef,useState} from 'react';
import {api,active,download,save,type Arrays,type Job,type Metrics,type Result} from './api';
import {Boundary,Data,Empty,ErrorText,Panel,Status,number,useAction} from './ui';
import {speciesColors,indices,type Trace} from './charts/data';
const Plot=lazy(()=>import('./charts/Plot'));
const Surface=lazy(()=>import('./charts/Surface'));
const tabs=['Overview','Cyclic voltammetry','Concentration profiles','Heatmap','3D explorer','Phase transport','Current components','Reaction analysis','Numerical diagnostics','Uncertainty'];
const cursor=(position:number)=>[{type:'line',xref:'x',yref:'paper',x0:position,x1:position,y0:0,y1:1,line:{color:'#f5be69',dash:'dot'}}];

function Cv({arrays,metrics}:{arrays:Arrays;metrics:Metrics}) {
  const [branch,setBranch]=useState('both');
  const traces=useMemo(()=>{
    const selected=metrics.branches.filter(scan=>branch==='both'||branch===scan.direction);
    const lines:Trace[]=selected.map(({direction,start_index,end_index})=>{
      const idx=indices(end_index-start_index+1,4000).map(k=>k+start_index);
      return {type:'scatter',mode:'lines',name:direction==='increasing'?'Increasing potential':'Decreasing potential',
        x:idx.map(k=>arrays.potential_V[k]), y:idx.map(k=>arrays.current_A[k]),line:{color:direction==='increasing'?'#61d8cc':'#ad9cf3'}};
    });
    for(const [name,peak] of Object.entries(metrics.peaks)) {
      if(peak&&(branch==='both'||branch===(name==='anodic'?'increasing':'decreasing')))lines.push({x:[peak.potential_V],y:[peak.current_A],name:name+' sampled peak',mode:'markers',marker:{color:'#f5be69',size:8}});
    }
    return lines;
  },[arrays,metrics,branch]);
  return <><div className="row"><span className="muted">Cycle 1</span><label>Scan branch <select value={branch} onChange={e=>setBranch(e.target.value)}><option value="both">Both branches</option><option value="increasing">Increasing potential</option><option value="decreasing">Decreasing potential</option></select></label></div>
    <Plot data={traces} x="Applied potential (V)" y="Faradaic current (A)"/>
    <div className="row">{Object.entries(metrics.peaks).map(([name,peak])=><span key={name} className="legend">{name}: {peak?number(peak.current_A)+' A at '+number(peak.potential_V)+' V':'Unavailable'}</span>)}
    <span className="legend">Peak separation: {metrics.sampled_peak_separation_V==null?'Unavailable':number(metrics.sampled_peak_separation_V)+' V'}</span></div>
    <details><summary>Backend sampled peak and charge metrics</summary><Data value={metrics}/></details></>;
}
function Chart({a,r,tab,at,setAt,species,scale}:{a:Arrays;r:Result['result'];tab:string;at:number;setAt:(i:number)=>void;species:number;scale:string}) {
  const heat=useMemo(()=>{
    if(tab!=='Heatmap')return [];
    const times=indices(a.time_s.length,450),xs=indices(a.x_m.length,240);
    return [{type:'heatmap',x:times.map(i=>a.time_s[i]),y:xs.map(i=>a.x_m[i]),
      z:xs.map(x=>times.map(t=>a.profiles_mol_m3[t][species][x])),colorscale:scale==='amber'?'Cividis':'Viridis',
      colorbar:{title:{text:'mol/m³'}},hovertemplate:'t %{x} s<br>x %{y} m<br>c %{z} mol/m³<extra></extra>'}];
  },[a,species,scale,tab]);
  const profiles=useMemo(()=>tab==='Concentration profiles'||tab==='Overview'?a.species_ids.flatMap((name,i)=>{
    const color=speciesColors[i]??speciesColors[0];
    const traces:Trace[]=[{x:a.x_m,y:a.profiles_mol_m3[at][i],name,mode:'lines',line:{color}}];
    if(a.surface_mol_m3?.[at]?.[i]!=null)traces.push({x:[0],y:[a.surface_mol_m3[at][i]],name:name+' surface',mode:'markers',marker:{color,size:8}});
    return traces;
  }):[],[a,at,tab]);
  const flux=useMemo(()=>{const pick=indices(a.time_s.length,5000);
    return [{x:pick.map(i=>a.time_s[i]),y:pick.map(i=>a.reaction_flux_mol_m2_s[i]),name:'Electrode reaction flux',line:{color:'#61d8cc'}}];
  },[a]);
  const inventory=useMemo(()=>{
    if(tab!=='Phase transport'||!a.inventory_mol?.length)return [];
    const pick=indices(a.time_s.length,5000);
    return a.species_ids.map((name,species)=>({name,mode:'lines',x:pick.map(i=>a.time_s[i]),y:pick.map(i=>a.inventory_mol[i]?.[species]??null),line:{color:speciesColors[species]}}));
  },[a,tab]);
  if(tab==='3D explorer')return <Surface arrays={a} index={at} setIndex={setAt} species={species} scale={scale}/>;
  if(tab==='Heatmap')return <Plot data={heat} x="Simulation time (s)" y="Position (m)" shapes={cursor(a.time_s[at])} onPoint={point=>{
    let nearest=0; a.time_s.forEach((time,i)=>{if(Math.abs(time-point.x)<Math.abs(a.time_s[nearest]-point.x))nearest=i;});setAt(nearest);
  }}/>;
  if(tab==='Phase transport')return <><p>The authorized planar route provides species transport in a homogeneous environment. Phase geometry, partitioning and interphase flux are unavailable.</p>
    {!!inventory.length&&<Plot data={inventory} x="Simulation time (s)" y="Species inventory (mol)" shapes={cursor(a.time_s[at])}/>}<Data value={r.transport}/></>;
  if(tab==='Current components'||tab==='Cyclic voltammetry')return <>{tab==='Current components'&&<p className="muted">The saved current is Faradaic. Capacitive and background currents are unavailable.</p>}<Cv arrays={a} metrics={r.metrics}/></>;
  if(tab==='Reaction analysis')return <Plot data={flux} x="Simulation time (s)" y="Electrode reaction flux (mol/m²/s)" shapes={cursor(a.time_s[at])}/>;
  if(tab==='Numerical diagnostics')return <Verification result={r}/>;
  if(tab==='Uncertainty')return <Empty>Generalized configuration uncertainty is outside the backend’s authorized scope. Reference studies are available under Uncertainty.</Empty>;
  return <Plot data={profiles} x="Position (m)" y="Concentration (mol/m³)"/>;
}
export function Verification({result}:{result:Result['result']}) {
  const verification=result.verification;
  const baseline=verification.baseline;
  const traces=useMemo(()=>{
    const residuals=Object.entries(baseline?.metrics??{}).filter(([,v])=>typeof v==='number'&&v>0);
    return residuals.length?[{type:'bar',x:residuals.map(([k])=>k),y:residuals.map(([,v])=>v),marker:{color:'#61d8cc'}}]:[];
  },[baseline]);
  return <><div className="row"><Status state={result.status}/><Status state={verification.status}/></div><p>{verification.scope}</p>
    {baseline?.checks&&<dl className="readout">{Object.entries(baseline.checks).map(([key,value])=><div key={key}><dt>{key.replaceAll('_',' ')}</dt><dd>{value===true?'Passed':value===false?'Failed':'Unavailable'}</dd></div>)}</dl>}
    {!!traces.length&&<><Plot data={traces} x="Audit metric" y="Positive normalized residual" logY/><p className="muted">Exact zero residuals are included in the audit table.</p></>}
    <details open><summary>Baseline checks</summary><Data value={verification.baseline}/></details>
    {['spatial','temporal','domain'].map(axis=><details key={axis}><summary>{axis} refinement</summary><Data value={verification.axis_studies?.[axis]??'Not evaluated'}/></details>)}</>;
}
function exportSeries(a:Arrays) {
  const lines=['time_s,potential_V,current_A,reaction_flux_mol_m2_s'];
  for(let i=0;i<a.time_s.length;i++)lines.push([a.time_s[i],a.potential_V[i],a.current_A[i],a.reaction_flux_mol_m2_s[i]].join(','));
  save(new Blob([lines.join('\n')],{type:'text/csv'}),'physimesh-waveform.csv');
}
function exportField(a:Arrays,species:number) {
  const parts:string[]=['time_s,position_m,concentration_mol_m3\n'];
  for(let t=0;t<a.time_s.length;t++)parts.push(a.x_m.map((x,j)=>[a.time_s[t],x,a.profiles_mol_m3[t][species][j]].join(',')).join('\n')+'\n');
  save(new Blob(parts,{type:'text/csv'}),'physimesh-concentration.csv');
}
export function Studio({job,result,id,view,onCancel}:{job?:Job;result?:Result;id:string;view:'studio'|'results'|'diagnostics';onCancel:()=>void}) {
  const [tab,setTab]=useState(view==='studio'?'3D explorer':'Overview');
  const [at,setAt]=useState(0);
  const [species,setSpecies]=useState(0);
  const [scale,setScale]=useState('teal');
  const [playing,setPlaying]=useState(false);
  const [speed,setSpeed]=useState(1);
  const actions=useAction();
  const r=result?.result;
  const a=r?.arrays;
  const last=Math.max(0,(a?.time_s.length??1)-1);
  const timeIndex=Math.min(at,last);
  const latest=useRef(timeIndex);
  latest.current=timeIndex;
  const viewTab=view==='diagnostics'?'Numerical diagnostics':tab;
  const moving=playing&&at<last;
  useEffect(()=>{
    if(!moving||!a)return;
    const times=a.time_s;
    const from=times[latest.current];
    const start=performance.now();
    const timer=setInterval(()=>{
      const target=from+(performance.now()-start)*speed/1000;
      let low=latest.current,high=last;
      while(low<high){
        const middle=Math.ceil((low+high)/2);
        if(times[middle]<=target)low=middle;else high=middle-1;
      }
      setAt(low);
    },40);
    return ()=>clearInterval(timer);
  },[moving,last,speed,a]);
  return <div className="studio-grid">
    <div className="stack">
      {view!=='diagnostics'&&<div className="tabs" aria-label="Analysis views">{tabs.map(t=><button className={t===tab?'selected':''} key={t} onClick={()=>setTab(t)}>{t}</button>)}</div>}
      <Panel title={viewTab} action={a&&<div className="row"><button onClick={()=>exportSeries(a)}>Waveform CSV</button>{['3D explorer','Heatmap','Concentration profiles'].includes(viewTab)&&<button onClick={()=>exportField(a,species)}>Field CSV</button>}</div>}>
        {a&&r?<><div className="row chart-tools">{['3D explorer','Heatmap'].includes(viewTab)&&<><label>Species <select aria-label="Species" value={species} onChange={e=>setSpecies(+e.target.value)}>{a.species_ids.map((s,i)=><option value={i} key={s}>{s}</option>)}</select></label>
          <label>Color scale <select value={scale} onChange={e=>setScale(e.target.value)}><option value="teal">{viewTab==='Heatmap'?'Viridis':'Teal'}</option><option value="amber">{viewTab==='Heatmap'?'Cividis':'Amber'}</option></select></label></>}</div>
          <Boundary key={viewTab}><Suspense fallback={<Empty>Loading visualization…</Empty>}><Chart a={a} r={r} tab={viewTab} at={timeIndex} setAt={setAt} species={species} scale={scale}/></Suspense></Boundary>
        </>:<Empty>{id?'The viewport loads saved arrays when execution succeeds.':'Review an experiment and start a simulation to populate the viewport.'}</Empty>}
      </Panel>
      {a&&view!=='diagnostics'&&<Panel title="Saved-result playback"><div className="row"><button className="primary" onClick={()=>{if(at>=last)setAt(0);setPlaying(!moving);}}>{moving?'Pause playback':'Play'}</button><button onClick={()=>{setPlaying(false);setAt(0);}}>Reset</button>
        <label>Speed <select value={speed} onChange={e=>setSpeed(+e.target.value)}>{[.25,.5,1,2,4].map(s=><option key={s} value={s}>{s}×</option>)}</select></label><span className="mono">{number(a.time_s[timeIndex])} s · Sample {timeIndex+1}/{last+1}</span></div>
        <input className="timeline" aria-label="Saved result time sample" type="range" min={0} max={last} value={timeIndex} onChange={e=>{setPlaying(false);setAt(+e.target.value);}}/></Panel>}
    </div>
    <aside className="stack">
      <Panel title="Execution"><Status state={job?.state}/>{id&&<p className="mono wrap">{id}</p>}
        {job&&active(job.state)&&job.state!=='cancelling'&&<button disabled={actions.busy} onClick={()=>void actions.run(async()=>{await api.cancel(job.id);onCancel();})}>Cancel execution</button>}
        <ErrorText error={actions.error??job?.failure}/>{!!job?.milestones?.length&&<ol className="milestones">{job.milestones.map((milestone,i)=><li key={i}>{typeof milestone==='string'?milestone.replaceAll('_',' '):JSON.stringify(milestone)}</li>)}</ol>}
        {r&&<><Status state={r.status}/><p className="muted">{r.route}</p><button onClick={()=>void actions.run(()=>download(api.evidence(id),'physimesh-evidence.json'))}>Evidence JSON</button></>}
      </Panel>
      <Panel title="Scientific values">{a&&r?<dl className="readout">{([
        ['Applied potential',a.potential_V[timeIndex],'V'],['Equilibrium potential',r.thermodynamics.equilibrium_potential_V[timeIndex],'V'],
        ['Faradaic current',a.current_A[timeIndex],'A'],['Electrode reaction flux',a.reaction_flux_mol_m2_s[timeIndex],'mol/m²/s'],
        ...a.species_ids.map((s,i)=>[s+' surface',a.surface_mol_m3[timeIndex]?.[i],'mol/m³'] as const)
      ] as const).map(([label,v,u])=><div key={label}><dt>{label}</dt><dd>{number(v)}{v!=null?' '+u:''}</dd></div>)}</dl>:<Empty>Awaiting a saved result.</Empty>}</Panel>
      {r&&<Panel title="Verification"><Status state={r.verification.status}/><p>{r.verification.scope}</p></Panel>}
    </aside>
  </div>;
}


