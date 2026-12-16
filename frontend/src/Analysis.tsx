import {lazy,Suspense,useEffect,useState} from 'react';
import {active,api,download,type ExperimentalSubmission,type Study} from './api';
import {pretty} from './examples';
import {Data,Empty,ErrorText,Panel,Status,useAction} from './ui';
import {useJob} from './run';
import {indices,type Trace} from './charts/data';
import {remember} from './recent';

const Plot=lazy(()=>import('./charts/Plot'));
interface Overlay {
  potential_V:number[];experimental_current_A:number[];simulated_current_A:number[];residual_A:number[];
}
interface MeasuredComparison {branches:{direction:string;overlay:Overlay}[]}
interface StudyResult {
  outputs:string[];parameters:string[];seed:number;draws:number;
  estimate:{first?:number[][];total?:number[][];statistics?:{quantiles:number[][]}};
}
interface StudyEvidence {rows:{index:number;record:{factors:number[];metrics:number[]}}[]}
async function referenceTrace(id:string,role:'baseline'|'optimized'):Promise<Trace> {
  const text=await (await api.referenceWaveform(id,role)).text();
  const rows=text.trim().split(/\r?\n/).slice(1);
  const values=indices(rows.length,4000).map(i=>rows[i].split(',').map(Number));
  return {x:values.map(row=>row[1]),y:values.map(row=>row[2]),name:role,line:{color:role==='baseline'?'#61d8cc':'#f5be69'}};
}
function measuredTraces(value:unknown):Trace[] {
  if(!value||typeof value!=='object'||!('branches' in value))return [];
  return (value as MeasuredComparison).branches.flatMap(branch=>{
    const {overlay,direction}=branch;
    const samples=indices(overlay.potential_V.length,3000);
    return (['experimental_current_A','simulated_current_A'] as const).map((series,i)=>({
      name:(i?'Simulated':'Measured')+' · '+direction,
      x:samples.map(j=>overlay.potential_V[j]),y:samples.map(j=>overlay[series][j]),
      line:{color:i?'#61d8cc':'#f5be69',dash:direction==='increasing'?'solid':'dot'}
    }));
  });
}
function StudyPlot({value,evidence}:{value:unknown;evidence?:StudyEvidence}) {
  const [metric,setMetric]=useState(0);
  if(!value||typeof value!=='object'||!('estimate' in value))return null;
  const {estimate,outputs,parameters}=value as StudyResult;
  const selected=Math.min(metric,outputs.length-1);
  const name=outputs[selected];
  const units=name.endsWith('_A')?' (A)':' (dimensionless)';
  const stats=estimate.statistics;
  const count=evidence?.rows.length??0;
  const samples=evidence?.rows.map(row=>row.record.metrics[selected])??[];
  const series:Trace[]=[{mode:'markers',x:evidence?.rows.map(row=>row.index),y:samples,name:'Saved sample',marker:{color:'#61d8cc',size:6}}];
  if(count&&stats?.quantiles)stats.quantiles.forEach((row,i)=>series.push({mode:'lines',x:[0,count-1],y:[row[selected],row[selected]],name:['5th percentile','Median','95th percentile'][i],line:{dash:'dot',color:i===1?'#f5be69':'#ad9cf3'}}));
  const sensitivity=estimate.total&&estimate.total.length===parameters.length&&estimate.total.every(row=>row.length===outputs.length);
  const sorted=sensitivity?parameters.map((p,i)=>({p,value:estimate.total![i][selected]})).sort((a,b)=>b.value-a.value):[];
  return <><label>Output <select value={selected} onChange={e=>setMetric(+e.target.value)}>{outputs.map((output,i)=><option key={output} value={i}>{output.replaceAll('_',' ')}</option>)}</select></label>
    <Suspense fallback={<Empty>Loading study plots…</Empty>}>
      {sensitivity&&<Plot data={[{type:'bar',x:sorted.map(row=>row.p),y:sorted.map(row=>row.value),marker:{color:'#61d8cc'}}]} x="Input factor" y="Total sensitivity index"/>}
      {!!count&&<Plot data={series} x="Saved evaluation index" y={name.replaceAll('_',' ')+units}/>}
    </Suspense></>;
}

const comparisonDefault:ExperimentalSubmission={csv:'',metadata:{dataset_id:'',provenance:'',relationship:'unknown',reference_electrode:'',potential_unit:'V',current_unit:'A'}};
export function Reports({id,known}:{id:string;known:string[]}) {
  const [key,setKey]=useState(id);
  const [kind,setKind]=useState<'generalized'|'reference'>('generalized');
  const [role,setRole]=useState<'baseline'|'optimized'>('baseline');
  const [report,setReport]=useState<{key:string;value:Record<string,unknown>}>();
  const actions=useAction();
  const identity=[kind,key,role].join('/');
  const load=(format:'json'|'pdf')=>kind==='generalized'?api.report(key,format):api.referenceReport(key,role,format);
  return <div className="stack"><Panel title="Canonical report">
    <div className="row"><select aria-label="Report family" value={kind} onChange={e=>setKind(e.target.value as typeof kind)}><option value="generalized">Generalized</option><option value="reference">Reference</option></select><input aria-label="Report run ID" placeholder="Run ID" value={key} list="report-runs" onChange={e=>setKey(e.target.value.trim())}/><datalist id="report-runs">{known.map(k=><option key={k} value={k}/>)}</datalist>
    {kind==='reference'&&<select aria-label="Reference role" value={role} onChange={e=>setRole(e.target.value as typeof role)}><option>baseline</option><option>optimized</option></select>}
    <button className="primary" disabled={!key||actions.busy} onClick={()=>void actions.run(async()=>{
      setReport({key:identity,value:await (await load('json')).json()});
      remember('reports',key,kind);
    })}>Open report</button>
    {(['json','pdf'] as const).map(format=><button key={format} disabled={!key||actions.busy} onClick={()=>void actions.run(async()=>{
      await download(load(format),'physimesh-report.'+format);remember('reports',key,kind);
    })}>Download {format.toUpperCase()}</button>)}</div><ErrorText error={actions.error}/>
  </Panel>{report?.key===identity?<div className="report-grid">{Object.entries(report.value).map(([name,value])=><Panel key={name} title={name.replaceAll('_',' ')}><Data value={value}/></Panel>)}</div>:<Empty>Enter the ID of a completed run to view or download its server-generated report.</Empty>}</div>;
}

export function Comparisons({id}:{id:string}) {
  const [mode,setMode]=useState('generalized');
  const [key,setKey]=useState(id);
  const [role,setRole]=useState<'baseline'|'optimized'>('baseline');
  const [submission,setSubmission]=useState(pretty(comparisonDefault));
  const [output,setOutput]=useState<{identity:string;value:unknown;traces:Trace[]}>();
  const actions=useAction();
  const identity=[mode,key,role,submission].join('/');
  async function compare() {
    if(mode==='reference') {
      const value=await api.referenceComparison(key);
      const traces=await Promise.all([referenceTrace(key,'baseline'),referenceTrace(key,'optimized')]);
      setOutput({identity,value,traces});
      remember('comparisons',key,'Reference baseline vs. optimized');
      return;
    }
    const body=JSON.parse(submission) as ExperimentalSubmission;
    const value=mode==='legacy-measured'?await api.measuredComparison(key,role,body):(await (await api.report(key,'json',body)).json()).experimental_comparison;
    setOutput({identity,value,traces:measuredTraces(value)});
    remember('comparisons',key,mode==='generalized'?'Generalized vs. measured':'Reference vs. measured');
  }
  return <div className="workspace-grid"><Panel title="Comparison inputs"><div className="form-grid"><label>Workflow<select value={mode} onChange={e=>setMode(e.target.value)}><option value="generalized">Generalized vs. measured CSV</option><option value="legacy-measured">Reference vs. measured CSV</option><option value="reference">Reference baseline vs. optimized</option></select></label><label>Run ID<input value={key} onChange={e=>setKey(e.target.value.trim())}/></label></div>
    {mode==='legacy-measured'&&<label>Role<select value={role} onChange={e=>setRole(e.target.value as typeof role)}><option>baseline</option><option>optimized</option></select></label>}
    {mode!=='reference'&&<><label className="file button">Load measured CSV<input type="file" accept=".csv,text/csv" onChange={e=>{const f=e.target.files?.[0];if(f)void actions.run(async()=>{const csv=await f.text();setSubmission(pretty({...JSON.parse(submission),csv}));});}}/></label><textarea aria-label="Experimental submission JSON" value={submission} onChange={e=>setSubmission(e.target.value)} spellCheck={false}/></>}
    <button className="primary" disabled={!key||actions.busy} onClick={()=>void actions.run(compare)}>Compare with API</button><ErrorText error={actions.error}/>
  </Panel><Panel title="Comparison evidence">{output?.identity===identity?<>{!!output.traces.length&&<Suspense fallback={<Empty>Loading comparison plot…</Empty>}><Plot data={output.traces} x="Applied potential (V)" y="Current (A)"/></Suspense>}<details open={!output.traces.length}><summary>Canonical comparison values and provenance</summary><Data value={output.value}/></details>{mode==='generalized'&&<button onClick={()=>void actions.run(()=>download(api.report(key,'pdf',JSON.parse(submission)),'physimesh-comparison.pdf'))}>Download comparison report</button>}</>:<Empty>The API checks comparison eligibility and returns quantitative results for the selected workflow.</Empty>}</Panel></div>;
}

export function Uncertainty() {
  const [id,setId]=useState('');
  const [selected,setSelected]=useState('');
  const [policy,setPolicy]=useState<Record<string,unknown>>();
  const [form,setForm]=useState<Study>({study:'independent',draws:2,seed:0,raw:'',expected_sha256:'',expected_source_sha256:'',exploratory_consent:false,assumed_consent:false,qualification_consent:false});
  const [result,setResult]=useState<{id:string;value:unknown;evidence?:StudyEvidence;error?:unknown}>();
  const poll=useJob(selected,api.study);
  const actions=useAction();
  const update=(fields:Partial<Study>)=>setForm(f=>({...f,...fields}));
  useEffect(()=>{
    if(poll.job?.state!=='succeeded')return;
    const key=poll.job.id;
    const controller=new AbortController();
    void api.studyResult(key,controller.signal).then(async value=>{
      if(controller.signal.aborted)return;
      setResult({id:key,value});
      try {
        const evidence=await (await api.studyEvidence(key,controller.signal)).json() as StudyEvidence;
        if(!controller.signal.aborted)setResult({id:key,value,evidence});
      } catch(error) {
        if(!controller.signal.aborted)setResult({id:key,value,error});
      }
    }).catch(error=>{if(!controller.signal.aborted)setResult({id:key,value:undefined,error});});
    return ()=>controller.abort();
  },[poll.job?.id,poll.job?.state]);
  return <div className="workspace-grid"><Panel title="Reference parameter study" action={<button disabled={actions.busy} onClick={()=>void actions.run(async()=>{
    const [p,ref]=await Promise.all([api.uncertaintyPolicy(),api.reference()]);
    setPolicy(p);update({raw:ref.raw,expected_sha256:ref.configuration_sha256,expected_source_sha256:String(p.source_sha256)});
  })}>Load exact reference</button>}>
    <div className="form-grid"><label>Study<select value={form.study} onChange={e=>update({study:e.target.value as Study['study']})}>{['independent','correlated','sobol','conditional'].map(v=><option key={v}>{v}</option>)}</select></label>
    <label>Draws<input type="number" min={2} max={16} value={form.draws} onChange={e=>update({draws:+e.target.value})}/></label><label>Seed<input type="number" min={0} max={4294967295} value={form.seed} onChange={e=>update({seed:+e.target.value})}/></label></div>
    {form.raw&&<details><summary>Source-bound reference configuration</summary><Data value={{configuration_sha256:form.expected_sha256,source_sha256:form.expected_source_sha256,configuration:JSON.parse(form.raw)}}/></details>}
    <div className="consents">{(['exploratory_consent','assumed_consent','qualification_consent'] as const).map((key,i)=><label key={key}><input type="checkbox" checked={form[key]} onChange={e=>update({[key]:e.target.checked})}/>{['Consent to exploratory use','Accept reference assumptions','Accept open qualification'][i]}</label>)}</div>
    <button className="primary" disabled={!form.raw||actions.busy} onClick={()=>void actions.run(async()=>{const job=await api.startStudy(form);setSelected(job.id);setId(job.id);})}>Start study</button><ErrorText error={actions.error}/>
    {!!policy&&<details><summary>Execution policy</summary><Data value={policy}/></details>}
  </Panel><Panel title="Uncertainty evidence"><div className="row"><input aria-label="Study run ID" value={id} onChange={e=>setId(e.target.value.trim())} placeholder="Study run ID"/><button disabled={!id} onClick={()=>{setSelected(id);poll.refresh();}}>Open study</button></div>
    <ErrorText error={poll.error}/>
    {poll.job&&<><Status state={poll.job.state}/><Data value={poll.job}/>
    <div className="row">{(active(poll.job.state)&&poll.job.state!=='cancelling'||poll.job.state==='interrupted')&&<button disabled={actions.busy} onClick={()=>void actions.run(async()=>{await api.studyCommand(selected,poll.job?.state==='interrupted'?'resume':'cancel');poll.refresh();})}>{poll.job.state==='interrupted'?'Resume':'Cancel'}</button>}
    {poll.job.state==='succeeded'&&<button disabled={actions.busy} onClick={()=>void actions.run(()=>download(api.studyEvidence(selected),'physimesh-uncertainty.json'))}>Evidence JSON</button>}</div></>}
    {result?.id===selected&&<><h3>Parameter uncertainty and sensitivity</h3><ErrorText error={result.error}/><StudyPlot value={result.value} evidence={result.evidence}/><Data value={result.value}/></>}
    <dl className="readout">{['Numerical uncertainty','Model-form uncertainty','Experimental measurement uncertainty'].map(category=><div key={category}><dt>{category}</dt><dd>Unavailable in this study</dd></div>)}</dl>
  </Panel></div>;
}
