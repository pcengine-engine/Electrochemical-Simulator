import {lazy,Suspense,useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {api,download,type Job,type JobStorage,type Result} from './api';
import {initial} from './examples';
import type {Reviewed} from './Builder';
import {Boundary,Data,Empty,ErrorText,Panel,Status,useAction} from './ui';
import {useJob} from './run';
import {recent} from './recent';
import './styles.css';

const Builder=lazy(()=>import('./Builder').then(m=>({default:m.Builder})));
const Studio=lazy(()=>import('./Studio').then(m=>({default:m.Studio})));
const Reports=lazy(()=>import('./Analysis').then(m=>({default:m.Reports})));
const Comparisons=lazy(()=>import('./Analysis').then(m=>({default:m.Comparisons})));
const Uncertainty=lazy(()=>import('./Analysis').then(m=>({default:m.Uncertainty})));
const FormulationIntelligence=lazy(()=>import('./ResearchIntegration').then(m=>({default:m.FormulationIntelligence})));
const HeldoutValidation=lazy(()=>import('./ResearchIntegration').then(m=>({default:m.HeldoutValidation})));
const Microemulsion=lazy(()=>import('./Microemulsion'));
const nav=[
  ['overview','Overview','M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'],
  ['experiment','Experiment builder','M8 3h8 M10 3v7L4 20h16l-6-10V3 M8 15h8'],
  ['presolver','Presolver','M4 7h16 M4 17h16 M8 4v6 M15 14v6'],
  ['formulation','Chemical formulation','M4 5h16v14H4z M8 9h8 M8 15h8'],
  ['heldout','Held-out validation','M4 4v16h16 M7 15l4-5 4 3 4-7'],
  ['studio','Simulation studio','M3 12h4l3-7 4 14 3-7h4'],
  ['microemulsion','Microemulsion Studio','M7 3C5 7 3 9 3 12a4 4 0 0 0 8 0c0-3-2-5-4-9Z M17 8c-2 4-4 6-4 9a4 4 0 0 0 8 0c0-3-2-5-4-9Z'],
  ['results','Results explorer','M4 4v16h16 M7 15l4-4 3 2 5-7'],
  ['diagnostics','Diagnostics','M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z M8 11l3 3 5-5'],
  ['uncertainty','Uncertainty','M3 18h18 M5 16c5 0 4-10 7-10s2 10 7 10'],
  ['comparisons','Comparisons','M4 7h16 M16 3l4 4-4 4 M20 17H4 M8 13l-4 4 4 4'],
  ['reports','Reports','M6 3h9l4 4v14H6z M14 3v5h5 M9 13h7 M9 17h7']
] as const;
type Page=typeof nav[number][0];
const getPage=():Page=>nav.find(n=>n[0]===location.hash.slice(1))?.[0]??'overview';
const readHistory=()=>{try{
  const ids:unknown=JSON.parse(localStorage.getItem('physimesh.generalized.runs')??'[]');
  return Array.isArray(ids)?ids.filter((item):item is string=>typeof item==='string').slice(0,15):[];
}catch{return [];}};
const guide:Record<Page,string>={
  overview:'Configure, run, and analyze planar electrochemical simulations.',
  experiment:'Configure a source-backed planar single-pair experiment.',
  presolver:'Inspect conditional property estimates and scientific authorization.',
  formulation:'Review chemical identities, formulation compatibility, evidence and solver handoff.',
  heldout:'Fit training scan rates and score predictions against an independent rate.',
  studio:'Monitor execution and explore saved concentration fields.',
  microemulsion:'Configure, run, and inspect oil-in-water, water-in-oil, and bicontinuous simulations.',
  results:'Inspect waveform, transport, and verification evidence.',
  diagnostics:'Review conservation and independent numerical refinement checks.',
  uncertainty:'Run and inspect bounded reference studies.',
  comparisons:'Compare supported solutions and supplied measurements.',
  reports:'Review and download canonical, source-bound reports.'
};

function SimulationStorage(){
  const [storage,setStorage]=useState<JobStorage>();
  const action=useAction();
  const refresh=()=>api.storage().then(setStorage);
  useEffect(()=>{void action.run(refresh);},[]);
  const mib=(bytes:number)=>(bytes/1024**2).toFixed(1)+' MiB';
  return <Panel title="Simulation storage" action={<button disabled={action.busy} onClick={()=>action.run(refresh)}>Refresh</button>}>
    <ErrorText error={action.error}/>
    {storage&&<>
      <p>{mib(storage.used_bytes)} / {mib(storage.budget_bytes)} active storage · {mib(storage.free_bytes)} disk free</p>
      <progress max={storage.budget_bytes} value={storage.used_bytes}/>
      <div className="row"><button disabled={action.busy||!storage.jobs.some(job=>['failed','cancelled'].includes(job.state))} onClick={()=>{if(window.confirm('Permanently delete failed and cancelled simulations?'))void action.run(async()=>{await api.purgeFailed();await refresh();});}}>Delete failed and cancelled</button></div>
      <details open><summary>Stored simulations ({storage.jobs.length})</summary><div className="history">{storage.jobs.map(item=><div className="history-row" key={item.id}><span className="mono wrap">{item.id}</span><Status state={item.state}/>{item.state==='succeeded'&&<button disabled={action.busy} onClick={()=>action.run(async()=>{await api.archiveJob(item.id);await refresh();})}>Archive</button>}</div>)}</div></details>
      <details><summary>Archived simulations ({storage.archives.length})</summary><div className="history">{storage.archives.map(item=><div className="history-row" key={item.id}><span className="mono wrap">{item.id}</span><span>{mib(item.bytes)}</span><button disabled={action.busy} onClick={()=>action.run(()=>download(api.archivedJob(item.id),item.id+'.sqlite'))}>Download archive</button></div>)}</div></details>
    </>}
  </Panel>;
}

function Overview({known,job,open,health,contract}:{known:string[];job?:Job;open:(id:string)=>void;health?:Record<string,unknown>;contract?:Record<string,unknown>}) {
  const [history,setHistory]=useState<Job[]>();
  const [historyError,setHistoryError]=useState<unknown>();
  useEffect(()=>{
    const controller=new AbortController();
    void api.history(controller.signal).then(r=>setHistory(r.jobs)).catch(e=>{if(!controller.signal.aborted)setHistoryError(e);});
    return ()=>controller.abort();
  },[]);
  return <div className="stack"><div className="hero">
    <svg className="hero-graphic" viewBox="0 0 440 220" aria-hidden="true"><defs><pattern id="grid" width="26" height="26" patternUnits="userSpaceOnUse"><path d="M0 26V0H26" fill="none" stroke="#314754" opacity=".66"/></pattern></defs><path fill="url(#grid)" d="M0 0h440v220H0z"/><path d="M78 32v156h22V32z M100 51h274v118H100z" fill="#213441" stroke="#63808e"/><path d="M100 51v118" stroke="#73e0d1" strokeWidth="3"/><path d="M125 72h221m-221 38h221m-221 38h221" stroke="#3c606c" strokeDasharray="2 7"/><path d="M215 94h-72l11-9m-11 9 11 9 M130 126h99l-11-9m11 9-11 9" stroke="#73e0d1" strokeWidth="2" fill="none"/><text x="51" y="207" fill="#a5c8d2" font-size="11">ELECTRODE</text><text x="254" y="207" fill="#a5c8d2" font-size="11">ELECTROLYTE DOMAIN</text></svg>
    <div className="hero-content"><span className="eyebrow">ELECTROCHEMICAL WORKBENCH</span><h2>Planar cyclic voltammetry</h2><p>Prepare a single-pair experiment, review its evidence, then inspect the saved simulation and numerical checks.</p><div className="row"><a className="button primary" href="#experiment">Create experiment <span aria-hidden="true">→</span></a><a className="button" href="#presolver">Open presolver</a></div></div></div>
    <div className="overview-grid">
      <Panel title="Available models"><div className="model"><span className="swatch"/><div><strong>Formal potential</strong><p>Concentration-form Butler–Volmer</p></div></div><div className="model"><span className="swatch amber"/><div><strong>Constant activity</strong><p>Standard potential with declared activity coefficients</p></div></div><a href="#experiment">Open hypothetical inputs →</a></Panel>
      <Panel title="Qualification"><Status state={String(contract?.qualification_status??'Unavailable')}/><p className="muted">{String(health?.experimental_validity??'Awaiting API status')}</p><details><summary>Release contract</summary><Data value={contract}/></details></Panel>
      <Panel title="Analysis"><div className="link-list"><a href="#results">Results explorer <span>→</span></a><a href="#comparisons">Compare simulations and data <span>→</span></a><a href="#reports">Open scientific reports <span>→</span></a></div></Panel>
    </div>
    <SimulationStorage/>
    <Panel title="Generalized simulation history" action={<span className="muted">This browser</span>}>{known.length?<div className="history">{known.map(id=><button key={id} onClick={()=>open(id)}><span className="mono wrap">{id}</span><Status state={job?.id===id?job.state:'Saved ID'}/><span>Open →</span></button>)}</div>:<Empty>No generalized runs yet. Start a reviewed experiment to add it here.</Empty>}</Panel>
    <Panel title="Reference simulation history"><ErrorText error={historyError}/>{history?.length?<div className="history">{history.map(item=><div className="history-row" key={item.id}><span className="mono wrap">{item.id}</span><Status state={item.state}/></div>)}</div>:<Empty>{history?'No reference runs available.':'Waiting for reference history.'}</Empty>}</Panel>
    <div className="report-grid">{(['reports','comparisons'] as const).map(kind=>{
      const items=recent(kind);
      return <Panel key={kind} title={'Recent '+kind} action={<a href={'#'+kind}>Open workspace →</a>}>
        {items.length?<div className="history">{items.map(item=><div className="history-row" key={item.id+item.label}><span className="mono wrap">{item.id}</span><span className="muted">{item.label}</span></div>)}</div>:<Empty>No {kind} opened in this browser yet.</Empty>}
      </Panel>;
    })}</div>
  </div>;
}

function App(){
  const [page,setPage]=useState(getPage);
  const [raw,setRaw]=useState(initial);
  const [reviewed,setReviewed]=useState<Reviewed|null>(null);
  const [id,setId]=useState('');
  const [entry,setEntry]=useState('');
  const [known,setKnown]=useState(readHistory);
  const [health,setHealth]=useState<Record<string,unknown>>();
  const [contract,setContract]=useState<Record<string,unknown>>();
  const [offline,setOffline]=useState<unknown>();
  const [generation,setGeneration]=useState(0);
  const [result,setResult]=useState<{id:string;data?:Result;error?:unknown}>();
  const poll=useJob(id,api.job);
  useEffect(()=>{
    const change=()=>setPage(getPage());
    addEventListener('hashchange',change);
    return ()=>removeEventListener('hashchange',change);
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    void Promise.all([api.status(controller.signal),api.contract(controller.signal)]).then(([s,c])=>{
      setHealth(s);setContract(c);setOffline(undefined);
    }).catch(error=>{if(!controller.signal.aborted){setOffline(error);setHealth(undefined);}});
    return ()=>controller.abort();
  },[generation]);
  useEffect(()=>{
    if(poll.job?.state!=='succeeded')return;
    const controller=new AbortController();
    const key=poll.job.id;
    void api.result(key,controller.signal).then(data=>{if(!controller.signal.aborted)setResult({id:key,data});})
      .catch(error=>{if(!controller.signal.aborted)setResult({id:key,error});});
    return ()=>controller.abort();
  },[poll.job?.id,poll.job?.state]);
  function open(key:string) {setId(key);setEntry(key);poll.refresh();location.hash='studio';}
  function started(job:Job){
    const keys=[job.id,...known.filter(k=>k!==job.id)].slice(0,15);
    setKnown(keys);
    try{localStorage.setItem('physimesh.generalized.runs',JSON.stringify(keys));}catch{}
    open(job.id);
  }
  return <div className="app-shell">
    <aside className="sidebar"><a className="brand" href="#overview"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2 29 9v14l-13 7L3 23V9zM3 9l13 7 13-7M16 16v14M10 5l13 7v14" fill="none" stroke="currentColor" strokeWidth="1.6"/></svg><span>PHYSIMESH<small>ELECTROCHEMICAL BETA</small></span></a>
      <nav aria-label="Workbench">{nav.map(([key,label,path])=><a key={key} href={'#'+key} aria-current={page===key?'page':undefined}><svg viewBox="0 0 24 24" aria-hidden="true"><path d={path} fill="none" stroke="currentColor" strokeWidth="1.55" strokeLinecap="round" strokeLinejoin="round"/></svg>{label}</a>)}</nav>
      <div className="sidebar-footer"><span className={'dot '+(health?'online':'')}/>{health?'Local API connected':offline?'API unavailable':'Connecting to local API'}</div>
    </aside>
    <main><header className="topbar"><span>Workbench <span className="muted">/</span> {nav.find(n=>n[0]===page)?.[1]}</span><button onClick={()=>setGeneration(x=>x+1)}><span className={'dot '+(health?'online':'')}/> {health?'Refresh API status':'Reconnect API'}</button></header>
      <div className="content"><ErrorText error={offline}/><div className="page-heading"><div><h1>{nav.find(n=>n[0]===page)?.[1]}</h1><p>{guide[page]}</p></div>
      {['studio','results','diagnostics'].includes(page)&&<form className="row" onSubmit={e=>{e.preventDefault();setId(entry.trim());poll.refresh();}}><input aria-label="Generalized run ID" value={entry} onChange={e=>setEntry(e.target.value)} placeholder="Generalized run ID"/><button disabled={!entry.trim()}>Open run</button></form>}</div>
      <Boundary key={page}><Suspense fallback={<Empty>Loading workspace…</Empty>}>
        {page==='overview'&&<Overview known={known} job={poll.job} open={open} health={health} contract={contract}/>}
        {page==='formulation'&&<FormulationIntelligence/>}
        {page==='heldout'&&<HeldoutValidation/>}
        {page==='microemulsion'&&<Microemulsion/>}
        {(page==='experiment'||page==='presolver')&&<Builder raw={raw} setRaw={setRaw} reviewed={reviewed} setReviewed={setReviewed} onStart={started} presolver={page==='presolver'}/>}
        {(page==='studio'||page==='results'||page==='diagnostics')&&<><ErrorText error={poll.error??(result?.id===id?result.error:undefined)}/><Studio key={id} job={poll.job} result={result?.id===id?result.data:undefined} view={page} id={id} onCancel={poll.refresh}/></>}
        {page==='uncertainty'&&<Uncertainty/>}{page==='comparisons'&&<Comparisons id={id}/>}
        {page==='reports'&&<Reports id={id} known={known}/>}
      </Suspense></Boundary></div>
    </main>
  </div>;
}
createRoot(document.getElementById('root')!).render(<App/>);

