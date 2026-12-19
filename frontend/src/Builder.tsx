import {useState} from 'react';
import {api,ApiError,type Authorization,type Experiment,type Job} from './api';
import {experiments,initial,pretty,screenings} from './examples';
import {Data,Empty,ErrorText,Panel,Status,useAction} from './ui';
import {prepare,seed,type Guide} from './guide';
import {GuidedFields} from './GuidedFields';

type RecordValue=Record<string,unknown>;
const record=(v:unknown):v is RecordValue=>typeof v==='object'&&v!==null&&!Array.isArray(v);
function read(raw:string):Experiment {
  const value:unknown=JSON.parse(raw);
  if(!record(value)||!record(value.configuration)||typeof value.formulation!=='string') throw new Error('Provide a configuration object and formulation name.');
  return value as unknown as Experiment;
}
function Inputs({value,onChange}:{value:unknown;onChange:(v:unknown)=>void}) {
  if(Array.isArray(value))return <div className="tree">{value.map((entry,i)=><details key={i}><summary>{record(entry)&&typeof entry.species_id==='string'?entry.species_id:'Entry '+(i+1)}</summary><Inputs value={entry} onChange={v=>onChange(value.map((item,j)=>i===j?v:item))}/></details>)}</div>;
  if(!record(value))return <span className="muted">{String(value??'Unspecified')}</span>;
  const quantity=record(value.quantity)?value.quantity:null;
  if(quantity&&typeof quantity.value==='number')return <div className="parameter"><label>{String(value.name)} <span>{String(quantity.units)} · {String(quantity.basis)}</span>
    <input type="number" step="any" value={quantity.value} onChange={e=>{if(e.target.value!=='')onChange({...value,quantity:{...quantity,value:e.target.valueAsNumber}});}}/></label>
    <details><summary>{String(value.evidence)} · {String(value.applicability)}</summary><Data value={value}/></details></div>;
  return <div className="tree">{Object.entries(value).map(([key,v])=>
    record(v)||Array.isArray(v)?<details key={key}><summary>{key.replaceAll('_',' ')}</summary><Inputs value={v} onChange={next=>onChange({...value,[key]:next})}/></details>:
    typeof v==='number'||typeof v==='string'||typeof v==='boolean'?<label key={key}>{key.replaceAll('_',' ')}<input type={typeof v==='boolean'?'checkbox':typeof v==='number'?'number':'text'} step="any" checked={typeof v==='boolean'?v:undefined} value={typeof v==='boolean'?undefined:v} onChange={e=>{if(typeof v!=='number'||e.target.value!=='')onChange({...value,[key]:typeof v==='number'?e.target.valueAsNumber:typeof v==='boolean'?e.target.checked:e.target.value});}}/></label>:null)}</div>;
}
export type Reviewed={raw:string;input:Experiment;authorization:Authorization};
export function Builder({raw,setRaw,reviewed,setReviewed,onStart,presolver}:{raw:string;setRaw:(r:string)=>void;reviewed:Reviewed|null;setReviewed:(r:Reviewed|null)=>void;onStart:(j:Job)=>void;presolver:boolean}) {
  const actions=useAction();
  const screenActions=useAction();
  const [screen,setScreen]=useState(pretty(screenings.Diffusivity));
  const [screened,setScreened]=useState<unknown>();
  const [mode,setMode]=useState<'guide'|'fields'|'json'>('guide');
  const [jsonDraft,setJsonDraft]=useState(raw);
  const [jsonEdited,setJsonEdited]=useState(false);
  const [prepared,setPrepared]=useState<ReturnType<typeof prepare>|null>(null);
  const [guide,setGuide]=useState<Guide>(()=>raw===initial()
    ?{values:{},confirm:false,pair:false,zero:false,disk:false,sample:false}
    :seed(read(raw)));
  const [dirty,setDirty]=useState(true);
  const [editError,setEditError]=useState<unknown>();
  let input:Experiment|undefined;
  try {input=read(raw);} catch {}
  const pending=mode==='guide'?dirty||!prepared?.result:mode==='json'&&jsonDraft!==raw;
  const current=!pending&&reviewed?.raw===raw?reviewed:null;
  const apiFailure=actions.error instanceof ApiError?actions.error:null;
  const detail=apiFailure?.detail;
  const message=record(detail)&&typeof detail.reason==='string'?detail.reason:
    Array.isArray(detail)?detail.map(issue=>record(issue)?[Array.isArray(issue.loc)?issue.loc.join(' › '):'Input',issue.msg].join(' · '):String(issue)).join('\n'):actions.error;
  const update=(fields:Partial<Experiment>)=>{if(input){setRaw(pretty({...input,...fields}));setReviewed(null);}};
  const authorize=()=>actions.run(async()=>{const input=read(raw);setReviewed({raw,input,authorization:await api.authorize(input)});});
  function changeGuide(next:Guide) {
    setGuide(next);setDirty(true);setReviewed(null);
  }
  function replace(input:Experiment,sample=false) {
    const next=pretty({...input,exploratory_consent:false,assumed_consent:false,estimated_consent:false});
    setRaw(next);setJsonDraft(next);setJsonEdited(false);setGuide(seed(input,sample));setPrepared(null);setDirty(true);setEditError(undefined);setReviewed(null);
  }
  function prepareDraft(confirmed?:Guide) {
    if(!input)return;
    if(confirmed)setGuide(confirmed);
    const next=prepare(confirmed??guide,input);
    setPrepared(next);setDirty(false);
    if(next.result)setRaw(pretty(next.result));
  }
  return <div className="workspace-grid">
    <Panel title={presolver?'Property screening':'Experiment configuration'}>
      {presolver?<><div className="row">{Object.entries(screenings).map(([name,value])=><button key={name} onClick={()=>{setScreen(pretty(value));setScreened(undefined);}}>{name}</button>)}</div><textarea aria-label="Screening request" value={screen} onChange={e=>setScreen(e.target.value)} spellCheck={false}/><button disabled={screenActions.busy} onClick={()=>void screenActions.run(async()=>setScreened(await api.screen(JSON.parse(screen))))}>Screen property</button><ErrorText error={screenActions.error}/>{screened!==undefined&&<Data value={screened}/>}</>:
      <><details className="advanced-entry"><summary>Advanced</summary><div className="label">Hypothetical inputs</div><div className="row">{Object.entries(experiments).map(([name,value])=><button key={name} onClick={()=>{replace(value,true);setMode(name==='Formal potential'?'guide':'fields');}}>{name}</button>)}</div><div className="row">
        <button onClick={()=>{setMode('guide');setEditError(undefined);}}>Guided entry</button>
        <button onClick={()=>{setMode('fields');setEditError(undefined);}}>Structured fields</button>
        <button onClick={()=>{setMode('json');if(!jsonEdited)setJsonDraft(raw);setEditError(undefined);}}>Edit JSON</button>
        <label className="file button">Import JSON<input type="file" accept=".json,application/json" onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)void file.text().then(text=>{replace(read(text));setMode('fields');}).catch(setEditError);}}/></label>
      </div></details><ErrorText error={editError}/>
      {mode==='guide'?<GuidedFields guide={guide} dirty={dirty} prepared={prepared} change={changeGuide} prepareDraft={prepareDraft}
          identity={Array.isArray(input?.configuration.species)?input.configuration.species.map(s=>String(s.species_id)):undefined}/>
      :mode==='json'||!input?<><textarea aria-label="Experiment request JSON" value={jsonDraft} onChange={e=>{setJsonDraft(e.target.value);setJsonEdited(true);setReviewed(null);}} spellCheck={false}/>
        <button onClick={()=>{try {const next=read(jsonDraft);replace(next);} catch(error) {setEditError(error);}}}>Apply JSON</button></>:<>
        <div className="form-grid"><label>Formulation<input value={input.formulation} onChange={e=>update({formulation:e.target.value})}/></label><label>Numerical setup<select value={input.numerics??'automatic'} onChange={e=>update({numerics:e.target.value as Experiment['numerics']})}><option>automatic</option><option>explicit</option></select></label></div>
        <Inputs value={input.configuration} onChange={v=>{const configuration=v as RecordValue;update({configuration});setGuide(seed({...input,configuration}));setDirty(true);}}/>
        {input.formulation_context&&<details><summary>Formulation context</summary><Inputs value={input.formulation_context} onChange={v=>update({formulation_context:v as RecordValue})}/></details>}
        {!!input.stokes_einstein?.length&&<details><summary>Stokes–Einstein inputs</summary><Inputs value={input.stokes_einstein} onChange={v=>update({stokes_einstein:v as unknown[]})}/></details>}
      </>}
      {(mode!=='guide'||!pending)&&<div className="consents">{(['exploratory_consent','assumed_consent','estimated_consent'] as const).map((key,i)=><label key={key}><input type="checkbox" checked={input?.[key]??false} onChange={e=>update({[key]:e.target.checked})}/>{['I consent to exploratory execution','I accept the declared assumptions','I accept the estimated properties'][i]}</label>)}</div>}</>}
    </Panel>
    <Panel title="Scientific readiness" action={<button disabled={actions.busy||(!presolver&&pending)} onClick={()=>void authorize()}>Review with API</button>}>
      <ErrorText error={message}/>
      {apiFailure&&<details><summary>Backend error details</summary><Data value={{status:apiFailure.status,detail}}/></details>}
      {current?<><div className="row"><Status state={current.authorization.status}/><Status state={current.authorization.experimental_validity}/></div>
      <p className="muted">{current.authorization.model_version} · {current.authorization.qualification_status}</p>
      <details open><summary>Numerical setup and estimated properties</summary><Data value={current.authorization.numerical_setup}/></details>
      <details><summary>Parameter evidence</summary><Data value={current.authorization.parameter_evidence}/></details>
      <details><summary>Reviewed configuration</summary><Data value={JSON.parse(current.authorization.configuration_json)}/></details>
      <button className="primary" disabled={actions.busy} onClick={()=>void actions.run(async()=>onStart(await api.submit(current.input,current.authorization)))}>Start simulation</button></>:
      <Empty>{mode==='guide'&&pending?'Evaluate the compound and confirm its properties to review scientific readiness.':'Review the current experiment to see the backend’s model selection, parameter evidence, and execution decision.'}</Empty>}
    </Panel>
  </div>;
}
