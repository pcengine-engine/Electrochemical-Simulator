import {useEffect,useState} from 'react';
import {active,type Job} from './api';
export function useJob(id:string, fetchJob:(id:string,s?:AbortSignal)=>Promise<Job>) {
  const [snapshot,setSnapshot]=useState<{id:string;job?:Job;error?:unknown}>();
  const [refresh,setRefresh]=useState(0);
  useEffect(()=>{
    if(!id)return;
    const controller=new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const job=await fetchJob(id,controller.signal);
        if(controller.signal.aborted)return;
        setSnapshot({id,job});
        if(active(job.state))timer=setTimeout(poll,1100);
      } catch(error) {
        if(!controller.signal.aborted) setSnapshot({id,error});
      }
    }
    void poll();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[id,fetchJob,refresh]);
  return {...(snapshot?.id===id?snapshot:undefined),refresh:()=>setRefresh(x=>x+1)};
}

