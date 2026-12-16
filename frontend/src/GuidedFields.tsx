import {useRef,useState} from 'react';
import {fields,findCompound,type Field,type Guide,type prepare} from './guide';

const groups:{title:string;keys:Field[]}[]=[
  {title:'Compound and solution',keys:['compound','solvent','electrolyte','buffer','ph']},
  {title:'Starting concentrations',keys:['oxidized','reduced']},
  {title:'Electrode setup',keys:['material','reference','diameter','area']},
  {title:'Voltage scan',keys:['start','vertex','scan']},
  {title:'Physical properties and evidence',keys:['temperature','oxD','redD','formal','kinetic','alpha','citation']}
];
export function GuidedFields({guide,change,prepared,prepareDraft,dirty,identity}:{guide:Guide;change:(g:Guide)=>void;prepared:ReturnType<typeof prepare>|null;prepareDraft:()=>void;dirty:boolean;identity?:readonly string[]}) {
  const profile=findCompound(guide.values.compound??'');
  const issues=dirty?[]:prepared?.issues??[];
  const [fileError,setFileError]=useState('');
  const [showProperties,setShowProperties]=useState(false);
  const latest=useRef(guide);
  latest.current=guide;
  const propertyIssues=issues.some(issue=>groups.at(-1)?.keys.includes(issue.field as Field));
  function edit(field:Field,value:string) {
    const resetPair=field==='compound';
    change({...guide,sample:resetPair?false:guide.sample,pair:resetPair?false:guide.pair,
      confirm:['compound','oxidized','reduced'].includes(field)?false:guide.confirm,
      values:{...guide.values,...(resetPair?{oxD:'',redD:'',formal:'',kinetic:'',alpha:'',citation:''}:{}),[field]:value}});
  }
  function renderFields(keys:Field[]){
    return <div className="form-grid">{keys.filter(field=>field!=='diameter'||guide.disk).map(field=>{
      const [label,example]=fields[field];
      return <label key={field}>{label}<input id={'guided-'+field} value={guide.values[field]??''}
        disabled={field==='reduced'&&guide.zero} placeholder={example} onChange={e=>edit(field,e.target.value)}
        aria-invalid={issues.some(issue=>issue.field===field)||undefined}
        list={field==='compound'?'guided-compounds':undefined}/>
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
    {groups.slice(0,-1).map(({title,keys})=><fieldset className="guided-group" key={title}><legend>{title}</legend>
      {title==='Electrode setup'&&<label><input type="checkbox" checked={guide.disk} onChange={e=>change({...guide,disk:e.target.checked})}/> Calculate area from a disk diameter</label>}
      {renderFields(keys)}
      {title==='Compound and solution'&&profile&&<label><input type="checkbox" checked={guide.pair} onChange={e=>change({...guide,pair:e.target.checked,confirm:false})}/> Use neutral {profile.name} and its radical anion for the first one-electron step</label>}
      {title==='Starting concentrations'&&<><p className="muted">Oxidized: {profile?profile.slug+'_neutral':identity?.[0]??'select a compound'} · Reduced: {profile?profile.slug+'_radical_anion':identity?.[1]??'select a compound'}</p>
      <div className="consents"><label><input type="checkbox" checked={guide.zero} onChange={e=>change({...guide,zero:e.target.checked,confirm:false})}/> No reduced species initially</label>
      <label><input type="checkbox" checked={guide.confirm} onChange={e=>change({...guide,confirm:e.target.checked})}/> Confirm starting concentrations for this pair</label></div></>}
    </fieldset>)}
    <details className="guided-group" open={showProperties||propertyIssues} onToggle={e=>setShowProperties(e.currentTarget.open)}>
      <summary>Physical properties and evidence</summary>
      {renderFields(groups.at(-1)!.keys)}
      <label className="file button">Reference evidence file<input type="file" accept=".csv,.txt,.pdf,.json"
        onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)void attach(file);}}/></label>
      {fileError&&<p className="error" role="alert">{fileError}</p>}
      <p className="muted">The draft retains the citation or file name and checksum as provenance. For conditional diffusivity screening, open Presolver. To compare a measured CV, upload its CSV in Comparisons after the run.</p>
    </details>
    <button className="primary" onClick={prepareDraft}>Prepare experiment</button>
    {issues.length>0&&<div className="error" role="alert"><strong>Complete these inputs</strong><ul>{issues.map(({field,message},i)=>
      <li key={field+i}>{fields[field as Field]?<a href={'#guided-'+field} onClick={e=>{e.preventDefault();document.getElementById('guided-'+field)?.focus();}}>{fields[field as Field][0]}</a>:field==='pair'?'Redox pair':'Concentration confirmation'} · {message}</li>)}</ul></div>}
    {!dirty&&prepared&&!!prepared.preview.length&&<div className="guided-preview"><h3>Normalized experiment</h3><dl className="readout">
      {prepared.preview.map(([label,original,value,unit])=><div key={label}><dt>{label} · {original}</dt><dd>{typeof value==='number'?Number(value.toPrecision(8)):value} {unit}</dd></div>)}
      <div><dt>Numerical setup</dt><dd>Automatic grid and timestep selected by the backend</dd></div></dl></div>}
  </>;
}
