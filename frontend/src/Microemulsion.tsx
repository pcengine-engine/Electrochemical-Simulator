import {lazy,Suspense,useEffect,useState} from 'react';
import {api,active,download,save,type Arrays,type Authorization,type Experiment,type Result,type ChemicalIdentity} from './api';
import ChemicalLookup from './ChemicalLookup';
import {evaluateMicroemulsion,type MicroInputs} from './microemulsionProperties';
import {Data,Empty,ErrorText,Panel,Status,number,useAction} from './ui';
import {useJob} from './run';
import Plot from './charts/Plot';
import type {Trace} from './charts/data';
import ow from '../../examples/microemulsion/oil_in_water.json';
import wo from '../../examples/microemulsion/water_in_oil.json';
import bi from '../../examples/microemulsion/bicontinuous.json';

const Surface=lazy(()=>import('./charts/Surface'));
const fixtures:Record<string,Experiment>={microemulsion_ow:ow as Experiment,microemulsion_wo:wo as Experiment,microemulsion_bicontinuous:bi as Experiment};
const labels:Record<string,string>={microemulsion_ow:'Oil-in-water',microemulsion_wo:'Water-in-oil',microemulsion_bicontinuous:'Bicontinuous'};
const groups=[
  ['Formulation',['water','oil','surfactant_identity','surfactant_concentration','cosurfactant_identity','cosurfactant_concentration','pressure','interfacial_tension']],
  ['Microstructure',['droplet_bins','bicontinuous_area_density','connected_transport_factors','electrode_phase']],
  ['Redox species',['oxidized','reduced']],
  ['Electrochemistry',['electrons','formal_potential','reference_electrode','temperature','electrode_area','rate_constant','transfer_coefficient','start','vertex','scan_rate']],
  ['Numerical grid',['length','time_step','grid_points']]
] as const;
const name=(key:string)=>key.replaceAll('_',' ');
const plotColors=['#72dcd1','#efbb72'];

function Field({label,value,change}:{label:string;value:unknown;change:(value:unknown)=>void}){
  if(label==='electrode phase')return <label>Electrode phase <select value={String(value)} onChange={e=>change(e.target.value)}><option>water</option><option>oil</option></select></label>;
  if(Array.isArray(value))return <fieldset><legend>{label}</legend>{value.map((item,i)=><Field key={i} label={'Bin '+(i+1)} value={item} change={next=>change(value.map((old,j)=>j===i?next:old))}/>)}<div className="row"><button type="button" disabled={value.length>=4} onClick={()=>change([...value,structuredClone(value.at(-1))])}>Add bin</button><button type="button" disabled={value.length<=1} onClick={()=>change(value.slice(0,-1))}>Remove last bin</button></div></fieldset>;
  if(value&&typeof value==='object'){
    const object=value as Record<string,unknown>;
    if(typeof object.value==='number'&&typeof object.units==='string')
      return <label>{label} ({object.units})<input type="number" step="any" required value={Number.isFinite(object.value)?object.value:''} onChange={e=>change({...object,value:e.currentTarget.valueAsNumber})}/></label>;
    return <fieldset><legend>{label}</legend><div className="form-grid micro-fields">{Object.entries(object).map(([key,item])=><Field key={key} label={name(key)} value={item} change={next=>change({...object,[key]:next})}/>)}</div></fieldset>;
  }
  if(typeof value==='number')return <label>{label}<input type="number" step="1" required value={Number.isFinite(value)?value:''} onChange={e=>change(e.currentTarget.valueAsNumber)}/></label>;
  return <label>{label}<input value={String(value??'')} onChange={e=>change(e.target.value)}/></label>;
}

type MicroArrays=Arrays&{
  phase_names:string[];
  phase_profiles_mol_m3:number[][][][];
  phase_inventory_mol:number[][][];
  integrated_interphase_rate_mol_s:number[][];
};
function Results({result,id}:{result:Result;id:string}){
  const [phase,setPhase]=useState(0);
  const [species,setSpecies]=useState(0);
  const [index,setIndex]=useState(0);
  const [view,setView]=useState('cv');
  const action=useAction();
  const run=result.result;
  const a=run.arrays as MicroArrays;
  if(!a.phase_names)return <Empty>This run belongs to the single-phase workspace.</Empty>;
  const display={...a,profiles_mol_m3:a.phase_profiles_mol_m3.map(frame=>frame[phase])};
  const v=a.time_s[index];
  const line=(x:number[],y:number[],label:string,color=0):Trace=>({x,y,name:label,type:'scatter',mode:'lines',line:{color:plotColors[color]}});
  const paired=(fn:(p:number)=>Trace)=>a.phase_names.map((_,p)=>fn(p));
  function csv(){
    const rows=a.time_s.map((t,i)=>[t,a.potential_V[i],a.current_A[i],a.reaction_flux_mol_m2_s[i],
      ...a.integrated_interphase_rate_mol_s[i],...a.phase_inventory_mol[i].flat()].join(','));
    save(new Blob([['time_s,potential_V,current_A,reaction_flux_mol_m2_s,water_to_oil_ox_mol_s,water_to_oil_red_mol_s,water_ox_mol,water_red_mol,oil_ox_mol,oil_red_mol',...rows].join('\n')],{type:'text/csv'}),'microemulsion-series.csv');
  }
  return <div className="stack">
    <Panel title="Results" action={<Status state={run.status}/>}>
      <p>{labels[run.route]} · {a.phase_names.join(' and ')} · {run.verification.status}</p>
      <div className="row">
        <label>Plot <select aria-label="Plot" value={view} onChange={e=>setView(e.target.value)}>
          <option value="cv">Cyclic voltammogram</option><option value="current">Current over time</option>
          <option value="profile">Concentration profiles</option><option value="exchange">Interphase transport</option>
          <option value="inventory">Phase inventories</option><option value="surface">3D concentration explorer</option>
        </select></label>
        <label>Species <select aria-label="Species" value={species} onChange={e=>setSpecies(Number(e.target.value))}>{a.species_ids.map((s,i)=><option key={s} value={i}>{s}</option>)}</select></label>
        {view==='surface'&&<label>Phase <select aria-label="Phase" value={phase} onChange={e=>setPhase(Number(e.target.value))}>{a.phase_names.map((p,i)=><option key={p} value={i}>{p}</option>)}</select></label>}
      </div>
      {['profile','surface'].includes(view)&&<label>Elapsed time {number(v)} s<input type="range" min={0} max={a.time_s.length-1} value={index} onChange={e=>setIndex(Number(e.target.value))}/></label>}
      {view==='cv'&&<Plot x="Potential (V)" y="Current (A)" data={[line(a.potential_V,a.current_A,'Faradaic current')]}/>}
      {view==='current'&&<Plot x="Time (s)" y="Current (A)" data={[line(a.time_s,a.current_A,'Faradaic current')]}/>}
      {view==='profile'&&<Plot x="Electrode distance (m)" y="Phase concentration (mol/m³)" data={paired(p=>line(a.x_m,a.phase_profiles_mol_m3[index][p][species],a.phase_names[p],p))}/>}
      {view==='exchange'&&<Plot x="Time (s)" y="Water → oil transfer (mol/s)" data={a.species_ids.map((s,i)=>line(a.time_s,a.integrated_interphase_rate_mol_s.map(row=>row[i]),s,i))}/>}
      {view==='inventory'&&<Plot x="Time (s)" y="Inventory (mol)" data={paired(p=>line(a.time_s,a.phase_inventory_mol.map(row=>row[p][species]),a.phase_names[p],p))}/>}
      {view==='surface'&&<><p className="muted">Homogenized {a.phase_names[phase]} concentration over electrode distance and time. Water is teal and oil is amber.</p><Suspense fallback={<Empty>Loading concentration surface…</Empty>}><Surface arrays={display} species={species} index={index} setIndex={setIndex} scale={phase===0?'teal':'amber'}/></Suspense></>}
      <div className="row">
        <button onClick={csv}>Series CSV</button>
        <button disabled={action.busy} onClick={()=>action.run(()=>download(api.evidence(id),'microemulsion-evidence.json'))}>Evidence JSON</button>
        {run.status==='EXECUTED_EXPLORATORY'&&(['json','pdf'] as const).map(format=><button key={format} disabled={action.busy} onClick={()=>action.run(()=>download(api.report(id,format),'microemulsion-report.'+format))}>Report {format.toUpperCase()}</button>)}
      </div><ErrorText error={action.error}/>
    </Panel>
    <Panel title="Scientific and numerical diagnostics"><details open><summary>Peaks and charge</summary><Data value={run.metrics}/></details>
      <details><summary>Morphology and transfer</summary><Data value={run.transport}/></details>
      <details><summary>Physics audit, refinements and morphology sensitivity</summary><Data value={run.verification}/></details>
    </Panel>
  </div>;
}

const readLastRun=()=>{try{return localStorage.getItem('physimesh.microemulsion.last')??'';}catch{return '';}};
export default function Microemulsion(){
  const [draft,setDraft]=useState<Experiment>(()=>({...structuredClone(ow),assumed_consent:false,exploratory_consent:false} as Experiment));
  const [inputs,setInputs]=useState<MicroInputs>({compound:'',water:'water',oil:'n-hexadecane',electrolyte:'0.1 M KCl',surfactant:'Hypothetical nonionic surfactant'});
  const [identity,setIdentity]=useState<ChemicalIdentity>();
  const [evaluation,setEvaluation]=useState<Awaited<ReturnType<typeof evaluateMicroemulsion>>>();
  const [ready,setReady]=useState(false);
  const [confirmed,setConfirmed]=useState(false);
  const [review,setReview]=useState<Authorization|null>(null);
  const [id,setId]=useState(readLastRun);
  const [entry,setEntry]=useState(id);
  const [result,setResult]=useState<{id:string;data?:Result;error?:unknown}>();
  const action=useAction();
  const poll=useJob(id,api.job);
  useEffect(()=>{
    if(poll.job?.state!=='succeeded')return;
    const controller=new AbortController();
    const key=poll.job.id;
    void api.result(key,controller.signal).then(data=>{if(!controller.signal.aborted)setResult({id:key,data});})
      .catch(error=>{if(!controller.signal.aborted)setResult({id:key,error});});
    return ()=>controller.abort();
  },[poll.job?.id,poll.job?.state]);
  function update(next:Experiment){setDraft(next);setReview(null);}
  function invalidate(){setReady(false);setConfirmed(false);setEvaluation(undefined);setReview(null);}
  function changeInput(key:keyof MicroInputs,value:string){
    setInputs(previous=>({...previous,[key]:value}));
    if(key==='compound')setIdentity(undefined);
    invalidate();
  }
  function edit(next:Experiment){update({...next,assumed_consent:false,exploratory_consent:false});setConfirmed(false);}
  async function evaluate(){
    if(!identity)return;
    const result=await evaluateMicroemulsion(identity,inputs,fixtures[route]);
    update(result.draft);setEvaluation(result);setReady(true);setConfirmed(false);
  }
  function open(key:string){
    setId(key);setEntry(key);poll.refresh();
    try{localStorage.setItem('physimesh.microemulsion.last',key);}catch{}
  }
  const route=String(draft.configuration.model_version);
  return <div className="stack">
    <Panel title="Microemulsion configuration">
      <label>Morphology <select aria-label="Morphology" disabled={action.busy} value={route} onChange={e=>{update({...structuredClone(fixtures[e.target.value]),assumed_consent:false,exploratory_consent:false});invalidate();}}>
        {Object.entries(labels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select></label>
      <div className="form-grid micro-fields">
        {([['compound','Compound'],['water','Aqueous solvent'],['oil','Oil solvent'],['electrolyte','Supporting electrolyte'],['surfactant','Surfactant']] as const).map(([key,label])=><label key={key}>{label}<input disabled={action.busy} value={inputs[key]} placeholder={key==='compound'?'e.g. TEMPO':key==='surfactant'?'e.g. Tween 80':''} onChange={e=>changeInput(key,e.target.value)}/></label>)}
      </div>
      <ChemicalLookup compact compound={inputs.compound} onIdentity={setIdentity}/>
      <div className="row evaluation-actions"><button type="button" className="primary" disabled={action.busy||!identity||Object.values(inputs).some(value=>!value.trim())} onClick={()=>action.run(evaluate)}>{action.busy?'Processing…':'Evaluate'}</button></div>
      <details><summary>Advanced configuration</summary>
      <button type="button" disabled={action.busy} onClick={()=>{update({...structuredClone(fixtures[route]),assumed_consent:false,exploratory_consent:false});setEvaluation(undefined);setReady(true);setConfirmed(false);}}>Load hypothetical example</button>
      <div className="row"><label>Import configuration <input type="file" accept=".json,application/json" disabled={action.busy} onChange={e=>{
        const input=e.currentTarget;
        const file=input.files?.[0];
        input.value='';
        if(file)void action.run(async()=>{
          if(file.size>256000)throw new Error('Configuration file exceeds 256 KB.');
          const parsed=JSON.parse(await file.text()) as Experiment;
          if(!parsed?.configuration||!Object.hasOwn(fixtures,String(parsed.configuration.model_version)))throw new Error('Choose a PHYSIMESH microemulsion request.');
          update({...parsed,assumed_consent:false,exploratory_consent:false});setEvaluation(undefined);setReady(true);setConfirmed(false);
        });
      }}/></label><button disabled={action.busy||!ready} onClick={()=>save(new Blob([JSON.stringify(draft,null,2)],{type:'application/json'}),'microemulsion-configuration.json')}>Export configuration</button></div></details>
      {ready&&<form className="property-stage" onSubmit={e=>{e.preventDefault();if(confirmed)void action.run(async()=>setReview(await api.authorize(draft)));}}>
        <h3>Experiment properties</h3>
        {evaluation&&<><p className="muted">Presolver properties loaded. Review the editable estimates and assumed formulation values.</p><details><summary>Property estimates, sources and assumptions</summary>
          {evaluation.notes.map(note=><p key={note}>{note}</p>)}
          {Object.entries(evaluation.profiles).map(([phase,profile])=><details key={phase}><summary>{phase} phase · {profile.source==='sqlite_cache'?'SQLite cache':'Presolver retrieval'}</summary><Data value={{fields:profile.fields,notes:profile.notes,screening:profile.screening}}/></details>)}
        </details></>}
        <fieldset disabled={action.busy} className="stack">
          <Field label="Formulation ID" value={draft.formulation} change={value=>{
            const configuration={...draft.configuration};
            const source=configuration.source as {conditions:Record<string,unknown>};
            configuration.source={...source,conditions:{...source.conditions,formulation:value}};
            edit({...draft,formulation:String(value),configuration});
          }}/>
          {groups.map(([label,keys])=><details key={label} open={label==='Redox species'||label==='Electrochemistry'}><summary>{label}</summary><div className={label==='Redox species'?'micro-species':'form-grid micro-fields'}>{keys.filter(key=>draft.configuration[key]!=null).map(key=>key==='electrode_phase'&&route!=='microemulsion_bicontinuous'?<p key={key}>Electrode contacts {String(draft.configuration[key])}.</p>:<Field key={key} label={name(key)} value={draft.configuration[key]} change={value=>{
            const configuration={...draft.configuration,[key]:value};
            if(key==='temperature'){
              const q=value as {value:number;units:string};
              const source=configuration.source as {conditions:Record<string,unknown>};
              configuration.source={...source,conditions:{...source.conditions,temperature_K:q.value+(q.units==='degC'?273.15:0)}};
            }
            edit({...draft,configuration});
          }}/>)}</div></details>)}
          <details><summary>Source and supported assumptions</summary><Data value={{source:draft.configuration.source,assumptions:draft.configuration.assumptions}}/></details>
          <div className="row"><button type="button" className="primary" disabled={confirmed} onClick={e=>{if(e.currentTarget.form?.reportValidity())setConfirmed(true);}}>Confirm properties</button>{confirmed&&<span className="property-confirmed">Properties confirmed</span>}</div>
          {confirmed&&<><div className="row"><label><input type="checkbox" checked={draft.assumed_consent} onChange={e=>update({...draft,assumed_consent:e.target.checked})}/> Accept declared assumptions</label>
            <label><input type="checkbox" checked={draft.exploratory_consent} onChange={e=>update({...draft,exploratory_consent:e.target.checked})}/> Consent to exploratory execution</label></div>
          <div className="row"><button type="submit" disabled={!draft.assumed_consent||!draft.exploratory_consent}>Review with API</button>
            <button type="button" className="primary" disabled={!review} onClick={()=>{if(review)void action.run(async()=>open((await api.submit(draft,review)).id));}}>Start simulation</button></div></>}
        </fieldset>
      </form>}
      <ErrorText error={action.error}/>
      {review&&<details open><summary>{review.status}</summary><Data value={{configuration_sha256:review.configuration_sha256,numerics:review.numerical_setup}}/></details>}
    </Panel>
    <Panel title="Simulation job" action={<Status state={poll.job?.state}/>}>
      <form className="row" onSubmit={e=>{e.preventDefault();open(entry.trim());}}><input aria-label="Microemulsion run ID" value={entry} onChange={e=>setEntry(e.target.value)}/><button disabled={!entry.trim()}>Open run</button></form>
      {poll.job&&<><p>{poll.job.milestones?.join(' · ')} {poll.job.failure}</p>{active(poll.job.state)&&<button disabled={action.busy} onClick={()=>action.run(async()=>{await api.cancel(id);poll.refresh();})}>Cancel job</button>}</>}
      <ErrorText error={poll.error??(result?.id===id?result.error:undefined)}/>
    </Panel>
    {id&&result?.id===id&&result.data&&<Results key={id} result={result.data} id={id}/>}
  </div>;
}
