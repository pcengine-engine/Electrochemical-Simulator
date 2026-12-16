import {useEffect,useRef} from 'react';
import type {Trace} from './data';
import Plotly from 'plotly.js-cartesian-dist-min';
export default function Plot({data,x,y,shapes,onPoint,logY}:{data:Trace[];x:string;y:string;shapes?:unknown[];logY?:boolean;onPoint?:(point:{x:number;y:number;pointIndex:number})=>void}) {
  const target=useRef<HTMLDivElement>(null);
  const listener=useRef(onPoint);
  listener.current=onPoint;
  useEffect(()=>{
    const node=target.current!;
    let current=true;
    const click=(event:{points:{x:number;y:number;pointIndex:number}[]})=>{if(event.points[0])listener.current?.(event.points[0]);};
    void Plotly.react(node,data,{
      uirevision:x+y,autosize:true,paper_bgcolor:'#121b24',plot_bgcolor:'#121b24',
      margin:{l:72,r:36,t:20,b:62},font:{family:'Inter, system-ui',color:'#aabcca',size:12},
      xaxis:{title:{text:x},gridcolor:'#263846',zerolinecolor:'#435766',automargin:true},
      yaxis:{type:logY?'log':'linear',title:{text:y},gridcolor:'#263846',zerolinecolor:'#435766',automargin:true},
      legend:{orientation:'h',y:1.1},shapes
    },{responsive:true,displaylogo:false,toImageButtonOptions:{format:'png',filename:'physimesh-plot',scale:2}}).then(()=>{
      if(!current)return;
      const graph=node as HTMLDivElement & {on?:(name:string,handler:typeof click)=>void;removeListener?:(name:string,handler:typeof click)=>void};
      graph.removeListener?.('plotly_click',click);
      graph.on?.('plotly_click',click);
    });
    return ()=>{current=false;(node as HTMLDivElement & {removeAllListeners?:(event:string)=>void}).removeAllListeners?.('plotly_click');};
  },[data,x,y,shapes,logY]);
  useEffect(()=>{const node=target.current!;return ()=>Plotly.purge(node);},[]);
  return <div className="plot" ref={target} aria-label={y+' versus '+x}/>;
}



