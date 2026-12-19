import {useEffect,useRef,useState} from 'react';
import {fields,findCompound,type Field,type Guide,type prepare} from './guide';
import ChemicalLookup from './ChemicalLookup';
import {api,type ChemicalIdentity} from './api';
import {Data,ErrorText} from './ui';

const groups:{title:string;keys:Field[]}[]=[
  {title:'Compound and solution',keys:['compound','solvent','electrolyte','buffer','ph']},
  {title:'Starting concentrations',keys:['oxidized','reduced']},
  {title:'Electrode setup',keys:['material','reference','diameter','area']},
  {title:'Voltage scan',keys:['start','vertex','scan']},
  {title:'Physical properties and evidence',keys:['temperature','oxD','redD','formal','kinetic','alpha','citation']}
];
const contextFields:Field[]=['solvent','electrolyte','material','reference','temperature','oxidized','reduced','ph','buffer','scan','redD','oxD','formal','redoxDirection','electrolyteConcentration','viscosity','radius','conductivity','redoxFreeEnergy'];
const propertyIdentity=(id?:string)=>!!id&&/^(?:pubchem:|cas:)/.test(id);
function requestedContext(guide:Guide) {
  return JSON.stringify(Object.fromEntries(contextFields.map(field=>[field,field==='reduced'&&guide.zero?'0 mM':guide.automatic?.applied[field]===guide.values[field]?'':guide.values[field]??''])));
}
export function GuidedFields({guide,change,prepared,prepareDraft,dirty,identity}:{guide:Guide;change:(g:Guide)=>void;prepared:ReturnType<typeof prepare>|null;prepareDraft:(confirmed?:Guide)=>void;dirty:boolean;identity?:readonly string[]}) {
  const profile=findCompound(guide.values.compound??'');
  const issues=dirty?[]:prepared?.issues??[];
  const [fileError,setFileError]=useState('');
  const [showProperties,setShowProperties]=useState(false);
  const latest=useRef(guide);
  latest.current=guide;
  const [recognized,setRecognized]=useState<{query:string;identity:ChemicalIdentity}>();
  const [propertyBusy,setPropertyBusy]=useState(false);
  const [propertyError,setPropertyError]=useState<unknown>();
  const query=guide.values.compound?.trim()??'';
  const chemicalId=recognized?.query===query?recognized.identity.canonical_id:undefined;
  const context=requestedContext(guide);
  const [evaluation,setEvaluation]=useState<{query:string;chemicalId:string;revision:number}|undefined>(()=>guide.automatic?{query,chemicalId:guide.automatic.profile.chemical_id,revision:0}:undefined);
  const [completedContext,setCompletedContext]=useState<string|undefined>(()=>guide.automatic?context:undefined);
  const evaluated=!!guide.evaluated||guide.sample||!!guide.automatic;
  const activeEvaluation=!!evaluation&&evaluation.query===query&&evaluation.chemicalId===chemicalId;
  const updating=activeEvaluation&&propertyIdentity(chemicalId)&&(propertyBusy||completedContext!==context);
  const autoPair=guide.automatic?.profile.pair;
  const latestChange=useRef(change);latestChange.current=change;
  useEffect(()=>{
    if(!activeEvaluation||!chemicalId||!propertyIdentity(chemicalId)||!query){setPropertyBusy(false);return;}
    if(completedContext===context&&!propertyError){setPropertyBusy(false);return;}
    const controller=new AbortController();
    setPropertyBusy(true);setPropertyError(undefined);
    const timer=setTimeout(()=>void api.compoundProperties(chemicalId,JSON.parse(context),controller.signal).then(result=>{
      if(controller.signal.aborted)return;
      const current=latest.current;
      if(current.values.compound?.trim()!==query||requestedContext(current)!==context)return;
      const values={...current.values};
      for(const field of Object.keys(current.automatic?.applied??{}) as Field[]) {
        if(values[field]===current.automatic?.applied[field]&&(current.automatic?.profile.chemical_id!==chemicalId||!result.fields[field]))delete values[field];
      }
      const applied:Partial<Record<Field,string>>={};
      for(const [key,item] of Object.entries(result.fields)) {
        const field=key as Field;
        if(!(field in fields))continue;
        if(!values[field]?.trim()||current.automatic?.applied[field]===values[field]) {
          values[field]=item.value;applied[field]=item.value;
        }
      }
      const next={...current,evaluated:true,values,automatic:{profile:result,applied}};
      setCompletedContext(requestedContext(next));
      latestChange.current(next);
      if(result.pair&&!current.evaluated)setShowProperties(true);
    }).catch(error=>{if(!controller.signal.aborted)setPropertyError(error);}).finally(()=>{if(!controller.signal.aborted)setPropertyBusy(false);}),350);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[activeEvaluation,chemicalId,query,context,evaluation?.revision]);
  const propertyIssues=issues.some(issue=>groups.at(-1)?.keys.includes(issue.field as Field));
  function evaluate() {
    if(!chemicalId)return;
    setCompletedContext(undefined);setPropertyError(undefined);
    setEvaluation(previous=>({query,chemicalId,revision:(previous?.revision??0)+1}));
    if(!propertyIdentity(chemicalId))change({...guide,evaluated:true});
  }
  function changeIdentity(match:ChemicalIdentity|undefined) {
    setRecognized(match?{query,identity:match}:undefined);
    if(evaluation&&((match&&evaluation.chemicalId!==match.canonical_id)||(!match&&recognized?.query===query))) {
      const values={...latest.current.values};
      for(const field of Object.keys(latest.current.automatic?.applied??{}) as Field[]) {
        if(values[field]===latest.current.automatic?.applied[field])delete values[field];
      }
      setEvaluation(undefined);setCompletedContext(undefined);setPropertyBusy(false);setPropertyError(undefined);
      change({...latest.current,values,evaluated:false,automatic:undefined,pair:false,confirm:false});
    }
  }
  function edit(field:Field,value:string) {
    const resetPair=field==='compound';
    const values={...guide.values};
    const applied={...guide.automatic?.applied};
    if(resetPair) {
      for(const key of Object.keys(applied) as Field[])if(values[key]===applied[key])delete values[key];
      if(guide.sample)for(const key of groups.slice(1).flatMap(group=>group.keys))delete values[key];
      setEvaluation(undefined);setCompletedContext(undefined);setPropertyBusy(false);setPropertyError(undefined);
    }
    delete applied[field];
    change({...guide,sample:resetPair?false:guide.sample,
      evaluated:resetPair?false:guide.evaluated,confirm:false,pair:resetPair?false:guide.pair,
      automatic:resetPair?undefined:guide.automatic?{...guide.automatic,applied}:undefined,
      values:{...values,...(resetPair?{oxD:'',redD:'',radius:'',formal:'',kinetic:'',alpha:'',redoxDirection:'',redoxFreeEnergy:'',oxidized:'',reduced:'',citation:''}:{}),[field]:value}});
  }
  function renderFields(keys:Field[]){
    return <div className="form-grid">{keys.filter(field=>field!=='diameter'||guide.disk).map(field=>{
      const [label,example]=fields[field];
      const suggestion=guide.automatic?.applied[field]===guide.values[field]?guide.automatic?.profile.fields[field]:undefined;
      return <label key={field}>{label}{field==='redoxDirection'?<select id={'guided-'+field} value={guide.values[field]??''} onChange={event=>edit(field,event.target.value)}><option value="oxidation">Oxidation</option><option value="reduction">Reduction</option></select>:<input id={'guided-'+field} value={guide.values[field]??''}
        disabled={field==='reduced'&&guide.zero} placeholder={example} onChange={e=>edit(field,e.target.value)}
        aria-invalid={issues.some(issue=>issue.field===field)||undefined}
        list={field==='compound'?'guided-compounds':undefined}/>}
        {suggestion&&evaluated&&<span className="property-evidence" title={[suggestion.method,...suggestion.limitations].join(' · ')}>{suggestion.evidence==='literature'?'Literature':suggestion.evidence==='estimated'?'Estimated / exploratory':'Suggested / assumed'}</span>}
        {issues.filter(i=>i.field===field).map(i=><span className="field-error" key={i.message}>{i.message}</span>)}</label>;
    })}</div>;
  }
  async function attach(file:File) {
    setFileError('');
    if(file.size>10*1024*1024){setFileError('Use an evidence file up to 10 MB or enter a citation.');return;}
    try {
      const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
      const hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
      const current=latest.current;
      if(current.values.compound!==guide.values.compound)return;
      const citation=[current.values.citation,'User-supplied evidence file '+file.name+' (SHA-256 '+hash+')'].filter(Boolean).join(' · ');
      change({...current,values:{...current.values,citation}});
    } catch {
      setFileError('Could not read the evidence file. Enter a citation instead.');
    }
  }
  return <>
    <datalist id="guided-compounds"><option value="Lawsone"/><option value="Juglone"/></datalist>
    <fieldset className="guided-group"><legend>Compound and solution</legend>
      {renderFields(['compound','solvent','electrolyte'])}
      <details><summary>Additional solution conditions</summary>{renderFields(['buffer','ph'])}</details>
      {!guide.sample&&query&&<ChemicalLookup key={query} compound={guide.values.compound} compact onIdentity={changeIdentity}/>}
      {!guide.sample&&<div className="row evaluation-actions"><button className="primary" disabled={!chemicalId||propertyBusy} onClick={evaluate}>{propertyBusy&&!evaluated?'Evaluating…':'Evaluate'}</button>{propertyBusy&&<span role="status" className="muted">{evaluated?'Updating dependent properties…':'Retrieving and estimating properties…'}</span>}</div>}
      <ErrorText error={propertyError}/>
    </fieldset>
    {evaluated&&<>
    <section className="property-stage"><div className="row"><h3>Experiment properties</h3>{!dirty&&prepared?.result&&<span className="property-confirmed">Confirmed</span>}</div>
      {guide.automatic&&<><p className="muted">{guide.automatic.profile.source==='sqlite_cache'?'Loaded from SQLite cache.':'Properties evaluated.'} {Object.keys(guide.automatic.applied).length} fields automatically filled.</p>
        {guide.automatic.profile.notes.map(note=><p className="muted" key={note}>{note}</p>)}
        <details><summary>Retrieved properties, estimates and sources</summary><Data value={guide.automatic.profile}/></details></>}
      {autoPair&&<><p><strong>{autoPair.name}</strong> · {autoPair.evidence==='assumed'?'Hypothetical one-electron pair':'One-electron redox pair'}</p>{renderFields(['redoxDirection'])}</>}
      {!autoPair&&profile&&<p><strong>{profile.name}</strong> · Neutral / radical anion pair</p>}
      {guide.sample&&profile&&<label><input type="checkbox" checked={guide.pair} onChange={e=>change({...guide,pair:e.target.checked,confirm:false})}/> Use neutral {profile.name} and its radical anion for the first one-electron step</label>}
    </section>
    {groups.slice(1,-1).map(({title,keys})=><fieldset className="guided-group" key={title}><legend>{title}</legend>
      {title==='Electrode setup'&&<label><input type="checkbox" checked={guide.disk} onChange={e=>change({...guide,disk:e.target.checked})}/> Calculate area from a disk diameter</label>}
      {renderFields(keys)}
      {title==='Starting concentrations'&&<><p className="muted">Oxidized: {autoPair?.oxidized??(profile?profile.slug+'_neutral':guide.sample?identity?.[0]??'select a compound':'Awaiting redox pair')} · Reduced: {autoPair?.reduced??(profile?profile.slug+'_radical_anion':guide.sample?identity?.[1]??'select a compound':'Awaiting redox pair')}</p>
      <div className="consents"><label><input type="checkbox" checked={guide.zero} onChange={e=>change({...guide,zero:e.target.checked,confirm:false})}/> No reduced species initially</label>
      {guide.sample&&<label><input type="checkbox" checked={guide.confirm} onChange={e=>change({...guide,confirm:e.target.checked})}/> Confirm starting concentrations for this pair</label>}</div></>}
    </fieldset>)}
    <details className="guided-group" open={showProperties||propertyIssues} onToggle={e=>setShowProperties(e.currentTarget.open)}>
      <summary>Physical properties and evidence</summary>
      {renderFields(groups.at(-1)!.keys)}
      {!guide.sample&&<details><summary>Solution and estimation inputs</summary>{renderFields(['electrolyteConcentration','viscosity','radius','conductivity','redoxFreeEnergy'])}<p className="muted">Viscosity and radius update transport estimates. Free energy refers to the one-electron reduction relative to the selected reference. Conductivity is a screening result; the planar CV model uses zero solution resistance.</p></details>}
      <label className="file button">Reference evidence file<input type="file" accept=".csv,.txt,.pdf,.json"
        onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)void attach(file);}}/></label>
      {fileError&&<p className="error" role="alert">{fileError}</p>}
      <p className="muted">The draft retains the citation or file name and checksum as provenance. For conditional diffusivity screening, open Presolver. To compare a measured CV, upload its CSV in Comparisons after the run.</p>
    </details>
    <div className="row evaluation-actions"><button className="primary" disabled={!!updating||!!propertyError} onClick={()=>prepareDraft(guide.sample?undefined:{...guide,pair:!!(autoPair||profile)||guide.pair,confirm:true})}>{guide.sample?'Prepare experiment':'Confirm properties'}</button>
      {!guide.sample&&<span className="muted">Confirms the displayed properties, redox pair and starting concentrations.</span>}</div>
    {issues.length>0&&<div className="error" role="alert"><strong>Complete these inputs</strong><ul>{issues.map(({field,message},i)=>
      <li key={field+i}>{fields[field as Field]?<a href={'#guided-'+field} onClick={e=>{e.preventDefault();document.getElementById('guided-'+field)?.focus();}}>{fields[field as Field][0]}</a>:field==='pair'?'Redox pair':'Concentration confirmation'} · {message}</li>)}</ul></div>}
    {!dirty&&prepared?.result&&!!prepared.preview.length&&<details className="guided-preview"><summary>Normalized experiment</summary><dl className="readout">
      {prepared.preview.map(([label,original,value,unit])=><div key={label}><dt>{label} · {original}</dt><dd>{typeof value==='number'?Number(value.toPrecision(8)):value} {unit}</dd></div>)}
      <div><dt>Numerical setup</dt><dd>Automatic grid and timestep selected by the backend</dd></div></dl></details>}
    </>}
  </>;
}
