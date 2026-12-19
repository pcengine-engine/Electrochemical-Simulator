import {useEffect,useRef,useState} from 'react';
import {api,type ChemicalLookup as Lookup,type ChemicalIdentity} from './api';
import {Data,ErrorText,Status} from './ui';

export default function ChemicalLookup({compound,onIdentity,compact=false}:{compound?:string;onIdentity?:(identity:ChemicalIdentity|undefined)=>void;compact?:boolean}) {
  const [input,setInput]=useState('');
  const query=(compound??input).trim();
  const [result,setResult]=useState<Lookup>();
  const [selected,setSelected]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState<unknown>();
  const [retry,setRetry]=useState(0);
  const identity=result?.candidates.find(candidate=>candidate.canonical_id===selected);
  const listener=useRef(onIdentity);listener.current=onIdentity;
  useEffect(()=>{listener.current?.(identity);},[identity]);
  const sources:Record<string,string>={local_registry:'Built-in registry',sqlite_cache:'Local SQLite cache',pubchem:'PubChem'};
  useEffect(()=>{
    setResult(undefined);setSelected('');setError(undefined);setBusy(false);
    if(!query)return;
    const controller=new AbortController();
    const timer=setTimeout(async()=>{
      setBusy(true);
      try {
        const found=await api.recognize(query,controller.signal);
        if(controller.signal.aborted)return;
        setResult(found);
        if(found.status==='EXACT_MATCH')setSelected(found.candidates[0]?.canonical_id??'');
      } catch (failure) {
        if(!controller.signal.aborted)setError(failure);
      } finally {
        if(!controller.signal.aborted)setBusy(false);
      }
    },650);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[query,retry]);
  return <div className={compact?'chemical-lookup-compact':'stack'}>
    {compound===undefined&&<div className="row"><input aria-label="Chemical name or identifier" value={input} onChange={event=>setInput(event.target.value)} placeholder="e.g. TEMPO or acetone" onKeyDown={event=>{if(event.key==='Enter'&&query)setRetry(value=>value+1);}}/><button disabled={!query||busy} onClick={()=>setRetry(value=>value+1)}>Recognize</button></div>}
    {busy&&<p role="status" className="muted">Identifying {query}…</p>}
    {result&&<>{compact&&identity?<div className="row chemical-match"><Status state={result.status}/><strong>{identity.name} · {identity.formula}</strong></div>:<><Status state={result.status}/><p>{result.status==='LOOKUP_UNAVAILABLE'?result.message:result.status==='NOT_FOUND'?'No identity found. Try a CAS number or SMILES.':result.status==='AMBIGUOUS'?'Several possible identities. Select the correct compound.':'One identity found. Review its details.'} {sources[result.source]&&<span className="muted">Source: {sources[result.source]}</span>}</p></>}
      {result.truncated&&<p className="muted">Only the first 20 candidates are shown. Refine the search for a specific identity.</p>}
      {result.status==='AMBIGUOUS'&&<label>Compound identity <select value={selected} onChange={event=>setSelected(event.target.value)}><option value="">Choose a candidate</option>{result.candidates.map(candidate=><option key={candidate.canonical_id} value={candidate.canonical_id}>{candidate.name} · {candidate.formula} · {candidate.canonical_id}</option>)}</select></label>}
      {identity&&<>{!compact&&<strong>{identity.name} · {identity.formula}</strong>}<details><summary>Compound details · {sources[result.source]??'Identity source'}</summary><a href={identity.locator} target="_blank" rel="noreferrer">{identity.canonical_id} · View identity source</a><Data value={identity}/></details>{!compact&&<p className="muted">Choose a redox reaction and supply its experimental parameters to simulate this compound.</p>}</>}
    </>}
    <ErrorText error={error}/>{(error||result?.status==='LOOKUP_UNAVAILABLE')&&<button onClick={()=>setRetry(value=>value+1)}>Retry lookup</button>}
  </div>;
}
