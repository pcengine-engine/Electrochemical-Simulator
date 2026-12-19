import json,sys,traceback
from pathlib import Path
import numpy as np
from test_stage5dv import make,p,audit
from electrochem.extensions.startup_readiness import run_with_readiness
from electrochem.general_cv import value
from reference import reference
k,off=map(float,sys.argv[1:]); name=f'k{k:g}_offset{off:g}'; out=Path('../fresh'); result={'k':k,'offset':off,'axes':{}}
def req(n,dt,L):
 q=make('fork',k,n,dt,L)
 if off:
  for pair in q.pairs:
   for key in ('start','vertex','end'): setattr(pair,key,p('E',value(getattr(pair,key),'V')+off,'V'))
 return q
for axis,cs in {'mesh':[(n,.005,.0006) for n in (60,120,240)],'time':[(240,d,.0006) for d in (.04,.02,.01)],'domain':[(n,.01,L) for n,L in [(120,.0003),(240,.0006),(480,.0012)]]}.items():
 try:
  runs=[]; records=[]
  for i,c in enumerate(cs):
   q=req(*c); x=run_with_readiness(q); o=x['scenario']; a=audit(q,o); runs.append(o); tag=f'{name}_{axis}_{i}.npz'; np.savez_compressed(out/tag,**{key:v for key,v in o.items() if isinstance(v,np.ndarray) and key!='profiles_mol_m3'}); records.append({'config':json.loads(q.to_json()),'diagnostics':x['diagnostics'],'audit':a,'arrays':tag})
  t=runs[0]['time_s']; metrics=[]
  for j in range(3):
   arr=[o['current_A'] if j==2 else o['reaction_current_A'][:,j] for o in runs]; a=[np.interp(t,o['time_s'],v) for o,v in zip(runs,arr)]; e=[float(np.linalg.norm(a[i+1]-a[i])/np.linalg.norm(a[i+1])) for i in (0,1)]; peak=float(max(abs(f(arr[2])-f(arr[1]))/max(abs(f(arr[2])),1e-12) for f in (min,max))); metrics.append({'l2':e,'peak_relative':peak,'passed':bool(e[1]<.01 and peak<.01 and (e[1]<e[0] or e[1]<1e-10))})
  result['axes'][axis]={'runs':records,'metrics':metrics,'passed':all(m['passed'] for m in metrics)}
 except Exception as e: result['axes'][axis]={'passed':False,'error':traceback.format_exc(),'resource_blocked':'resource budget' in str(e)}
 (out/(name+'.json')).write_text(json.dumps(result,indent=2))
q=req(60,.02,.0006); x=run_with_readiness(q); o=x['scenario']; ref=reference(q,o); result['reference']={key:float(np.max(abs(v-o[key]))) for key,v in ref.items()}; result['reference_pass']=all(np.allclose(v,o[key],rtol=1e-8,atol=1e-9 if 'surface' in key else 1e-12) for key,v in ref.items()); np.savez_compressed(out/(name+'_reference.npz'),**ref,**{'production_'+key:o[key] for key in ref}); result['passed']=all(a['passed'] for a in result['axes'].values()) and result['reference_pass']; (out/(name+'.json')).write_text(json.dumps(result,indent=2)); print(name,result['passed'])
