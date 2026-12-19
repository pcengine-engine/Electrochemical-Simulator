import json,sys,numpy as np
from pathlib import Path
from test_stage5ev import case
from test_stage5e import make_activity
from test_stage5dv import audit,p
from electrochem.extensions.activity_network import *
from electrochem.extensions.activity_startup import startup
from verification.activity_reference import reference
out=Path('../fresh'); top,variant,axis=sys.argv[1:]; runs=[]; records=[]
cs={'mesh':[(n,.005,.0006) for n in (60,120,240)],'time':[(240,d,.0006) for d in (.04,.02,.01)],'domain':[(n,.01,L) for n,L in [(120,.0003),(240,.0006),(480,.0012)]]}[axis]
for i,c in enumerate(cs):
 q=make_activity(1. if variant=='ideal' else 2.,*c) if top=='fork' else case(top,*c)
 if variant=='stress':
  for pair in q.pairs:
   pair.reaction.rate_constant=p('k',value(pair.reaction.rate_constant,'m/s')*1000,'m/s')
   for key in ('start','vertex','end'): setattr(pair,key,p('E',value(getattr(pair,key),'V')+.2,'V'))
 o=run_activity_network(q); m=audit(effective_request(q),o); d=startup(q); assert all(float(r['scaled_difference'])<1e-12 for r in d['reactions']); rec=dict(config=json.loads(q.to_json()),audit=m,startup=d,first_current_A=float(o['current_A'][1])); runs.append(o)
 if axis=='mesh' and i in (0,1):
  ref=reference(q,o['time_s'],o['potential_V']); rec['reference']={k:float(np.max(abs(v-o[k]))) for k,v in ref.items()}; rec['reference_pass']=all(np.allclose(v,o[k],rtol=1e-8,atol=1e-12 if k in ('surface_mol_m3','surface_activities') else 1e-15) for k,v in ref.items()); np.savez_compressed(out/f'{top}_{variant}_{axis}_{i}_ref.npz',**ref)
 records.append(rec); np.savez_compressed(out/f'{top}_{variant}_{axis}_{i}.npz',**{k:v for k,v in o.items() if isinstance(v,np.ndarray) and k!='profiles_mol_m3'})
t=runs[0]['time_s']; metrics=[]
for j in range(3):
 arr=[o['current_A'] if j==2 else o['reaction_current_A'][:,j] for o in runs]; a=[np.interp(t,o['time_s'],v) for o,v in zip(runs,arr)]; e=[float(np.linalg.norm(a[i+1]-a[i])/np.linalg.norm(a[i+1])) for i in (0,1)]; peak=float(max(abs(f(arr[2])-f(arr[1]))/max(abs(f(arr[2])),1e-12) for f in (min,max))); metrics.append(dict(l2=e,peak_relative=peak,passed=bool(e[1]<.01 and peak<.01 and (e[1]<e[0] or e[1]<1e-10))))
(out/f'{top}_{variant}_{axis}.json').write_text(json.dumps(dict(records=records,metrics=metrics,passed=all(m['passed'] for m in metrics) and all(r.get('reference_pass',True) for r in records)),indent=2)); print(metrics)
