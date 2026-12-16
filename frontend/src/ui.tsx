import {Component,useState,type ReactNode} from 'react';
import {pretty} from './examples';
export function Panel({title,action,children,className=''}:{title:string;action?:ReactNode;children:ReactNode;className?:string}) {
  return <section className={'panel '+className}><header className="panel-head"><h2>{title}</h2>{action}</header><div className="panel-body">{children}</div></section>;
}
export function ErrorText({error}:{error:unknown}) {
  return error ? <p className="error" role="alert">{error instanceof Error?error.message:String(error)}</p>:null;
}
export function Data({value}:{value:unknown}) {
  if(value==null) return <p className="muted">Unavailable</p>;
  return <pre className="data">{pretty(value)}</pre>;
}
export function Empty({children}:{children:ReactNode}) {
  return <div className="empty">{children}</div>;
}
export const number=(v:number|null|undefined)=>v==null||!Number.isFinite(v)?'Unavailable':Intl.NumberFormat('en',{maximumSignificantDigits:6}).format(v);
export function useAction() {
  const [error,setError]=useState<unknown>(null);
  const [busy,setBusy]=useState(false);
  return {error,busy,run:async (action:()=>Promise<void>)=>{
    setError(null); setBusy(true);
    try {await action();} catch (e) {setError(e);} finally {setBusy(false);}
  }};
}
export class Boundary extends Component<{children:ReactNode},{error:Error|null}> {
  state={error:null};
  static getDerivedStateFromError(error:Error){return {error};}
  render(){return this.state.error?<ErrorText error={this.state.error}/>:this.props.children;}
}
export function Status({state}:{state?:string}) {
  return <span className={'status '+(state==='failed'||state==='VERIFICATION_FAILED'?'bad':state==='succeeded'?'good':'')}>{state??'Unavailable'}</span>;
}
