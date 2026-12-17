import {useState} from 'react';
import {response} from './api';
import {Data,ErrorText,Panel,number,useAction} from './ui';

type Mode = 'historical'|'synthetic'|'uploaded';
type Constituent = {
  input:{query:string;role:string;additional_roles:string[]};
  status:string;
  matches:{name:string}[];
  confirmation:string;
};
type Candidate = {
  candidate_id:string;status:string;score:number|null;constituents:Constituent[];
  reasons:string[];missing:string[];unresolved_properties:string[];conflicts:string[];
  evidence:unknown[];ranking_vector:unknown[];property_screens:unknown[];
};
type Bundle = {
  bundle_sha256:string;
  report:{manifest_sha256:string;candidates:Candidate[];request:{objective:string;observations:string[]}};
  handoff?:{status:string;reason?:string;expected_sha256?:string};
};

export default function Formulation() {
  const [input,setInput]=useState('');
  const [filename,setFilename]=useState('');
  const [mode,setMode]=useState<Mode>('historical');
  const [bundle,setBundle]=useState<Bundle>();
  const [frozen,setFrozen]=useState<Bundle>();
  const [reportJson,setReportJson]=useState('');
  const [frozenJson,setFrozenJson]=useState('');
  const [selected,setSelected]=useState('');
  const [consent,setConsent]=useState(false);
  const [assumptions,setAssumptions]=useState(false);
  const [uploadError,setUploadError]=useState<unknown>();
  const action=useAction();
  const candidate=bundle?.report.candidates.find(item=>item.candidate_id===selected);
  function choose(next:Mode) {
    setMode(next);setBundle(undefined);setFrozen(undefined);setSelected('');setConsent(false);setAssumptions(false);
  }
  async function readFile(file:File|undefined) {
    choose('uploaded');setInput('');setFilename('');setUploadError(undefined);
    if(!file) return;
    try {
      if(file.size>1_000_000) throw new Error('Use a formulation JSON file smaller than 1 MB.');
      const text=await file.text();
      const value:unknown=JSON.parse(text);
      if(!value||typeof value!=='object'||Array.isArray(value)) throw new Error('The formulation file must contain a JSON object.');
      setInput(text);setFilename(file.name);
    } catch(error) {setUploadError(error);}
  }
  function runReview(freeze=false) {
    void action.run(async()=>{
      const request={example:mode,input:mode==='uploaded'?input:'',candidate_id:freeze?selected:'',
        manifest_sha256:freeze?bundle?.report.manifest_sha256??'':'',consent:freeze&&consent,assumed_consent:freeze&&assumptions};
      const res=await response('/v1/formulation/review',request);
      const text=await res.text();
      const result:Bundle=JSON.parse(text);
      if(freeze) {setFrozen(result);setFrozenJson(text);}
      else {
        setBundle(result);setReportJson(text);setFrozen(undefined);setConsent(false);setAssumptions(false);
        setSelected(result.report.candidates[0]?.candidate_id??'');
      }
    });
  }
  function save() {
    const blob=new Blob([frozen?frozenJson:reportJson],{type:'application/json'});
    const url=URL.createObjectURL(blob);
    const link=document.createElement('a');
    link.href=url;
    link.download='formulation-evidence.json';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  const findings=candidate?[...candidate.reasons,...candidate.missing,
    ...candidate.conflicts.map(name=>'Conflicting evidence for '+name),
    ...candidate.unresolved_properties.map(name=>'Unresolved property · '+name)]:[];
  return <Panel title="Chemical formulation" className="formulation-review">
    <div className="stack">
      <div className="row">
        <label>Formulation input <select value={mode} disabled={action.busy} onChange={event=>choose(event.target.value as Mode)}>
          <option value="historical">Historical NMPI</option><option value="synthetic">Synthetic reference</option>
          <option value="uploaded">Upload formulation JSON</option>
        </select></label>
        {mode==='uploaded'&&<label>Formulation file <input aria-label="Formulation file" type="file" accept=".json,application/json"
          disabled={action.busy} onChange={event=>void readFile(event.target.files?.[0])}/></label>}
        <button type="button" disabled={action.busy||(mode==='uploaded'&&!input)} onClick={()=>runReview()}>Review formulation</button>
      </div>
      <ErrorText error={uploadError??action.error}/>
      {action.busy&&<p role="status">Reviewing formulation evidence…</p>}
      {mode==='uploaded'&&filename&&<p className="muted wrap">{filename}</p>}
      {bundle&&candidate&&<>
        <p>{bundle.report.request.objective}</p>
        {bundle.report.request.observations.map(note=><p key={note} className="muted">{note}</p>)}
        {bundle.report.candidates.length>1&&<label>Candidate <select value={selected} disabled={action.busy} onChange={event=>{
          setSelected(event.target.value);setFrozen(undefined);setConsent(false);setAssumptions(false);
        }}>{bundle.report.candidates.map(item=><option key={item.candidate_id} value={item.candidate_id}>
          {item.candidate_id} · {item.status}{item.score===null?'':' · '+number(item.score)}
        </option>)}</select></label>}
        <p role="status">Decision · {candidate.status}</p>
        <div className="formulation-table" tabIndex={0} role="region" aria-label="Constituent identities">
          <table><thead><tr><th scope="col">Constituent</th><th scope="col">Registry matches</th><th scope="col">Role</th><th scope="col">Confirmation</th></tr></thead>
            <tbody>{candidate.constituents.map((item,index)=><tr key={index}>
              <th scope="row">{item.input.query}</th><td>{item.matches.map(match=>match.name).join(', ')||item.status}</td>
              <td>{[item.input.role,...item.input.additional_roles].join(', ')}</td><td>{item.confirmation}</td>
            </tr>)}</tbody>
          </table>
        </div>
        {findings.length>0&&<details><summary>Evidence needed and compatibility findings</summary><ul>
          {findings.map((finding,index)=><li key={index}>{finding}</li>)}
        </ul></details>}
        {(candidate.evidence.length>0||candidate.property_screens.length>0)&&<details><summary>Property evidence and ranking trace</summary>
          <Data value={{evidence:candidate.evidence,ranking:candidate.ranking_vector,screens:candidate.property_screens}}/>
        </details>}
        {candidate.status==='READY_FOR_REVIEW'&&<div className="stack">
          <label><input type="checkbox" checked={consent} disabled={action.busy} onChange={event=>{setConsent(event.target.checked);setFrozen(undefined);}}/>Confirm this formulation for exploratory review</label>
          <label><input type="checkbox" checked={assumptions} disabled={action.busy} onChange={event=>{setAssumptions(event.target.checked);setFrozen(undefined);}}/>Accept the declared hypothetical inputs</label>
          <div className="row"><button type="button" disabled={!consent||action.busy} onClick={()=>runReview(true)}>Freeze formulation</button></div>
        </div>}
        {frozen?.handoff&&<p role="status">{frozen.handoff.status==='EXPLORATORY_READY'
          ?'The closed synthetic reference is eligible for solver review. The bundle records the frozen request.'
          :frozen.handoff.reason}</p>}
        <div className="row"><button type="button" disabled={action.busy} onClick={save}>Download formulation evidence</button></div>
      </>}
    </div>
  </Panel>;
}
