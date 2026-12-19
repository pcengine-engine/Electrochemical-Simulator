import json,sys,numpy as np
from pathlib import Path
from test_stage5ev import case
from test_stage5dv import audit
from electrochem.extensions.activity_network import *
from electrochem.general_cv import value
out=Path('../fresh'); g=sys.argv[1]; axis=sys.argv[2]; runs=[]; records=[]
cs={'mesh':[(n,.005,.0006) for n in (60,120,240)],'time':[(240,d,.0006) for d in (.04,.02,.01)],'domain':[(n,.01,L) for n,L in [(120,.0003),(240,.0006),(480,.0012)]]}[axis]
for i,c in enumerate(cs):
 q=case(g,*c); o=run_activity_network(q); m=audit(effective_request(q),o); direct=[]
 for pair in q.pairs:
  r=pair.reaction; x,y=sorted(r.stoichiometry,key=r.stoichiometry.get); a,b=[o['surface_activities'][:,o['species_ids'].index(s)] for s in (x,y)]; eta=r.electrons*F/(R*value(pair.temperature,'K'))*(o['potential_V']-value(r.potential,'V')); alpha=value(r.transfer_coefficient,'1'); direct.append(value(r.rate_constant,'m/s')*1000*(a*np.exp(-alpha*eta)-b*np.exp((1-alpha)*eta)))
 residual=np.max(abs(np.array(direct).T[1:]-o['reaction_flux_mol_m2_s'][1:])); assert residual<1e-9; m['direct_activity_flux_residual']=float(residual); records.append({'config':json.loads(q.to_json()),'audit':m}); runs.append(o); np.savez_compressed(out/f'{g}_{axis}_{i}.npz',**{k:v for k,v in o.items() if isinstance(v,np.ndarray) and k!='profiles_mol_m3'})
t=runs[0]['time_s']; metrics=[]
for j in range(3):
 arr=[o['current_A'] if j==2 else o['reaction_current_A'][:,j] for o in runs]; a=[np.interp(t,o['time_s'],v) for o,v in zip(runs,arr)]; e=[float(np.linalg.norm(a[i+1]-a[i])/np.linalg.norm(a[i+1])) for i in (0,1)]; peak=float(max(abs(f(arr[2])-f(arr[1]))/max(abs(f(arr[2])),1e-12) for f in (min,max))); metrics.append({'l2':e,'peak_relative':peak,'passed':bool(e[1]<.01 and peak<.01 and (e[1]<e[0] or e[1]<1e-10))})
(out/f'{g}_{axis}.json').write_text(json.dumps({'records':records,'metrics':metrics,'passed':all(m['passed'] for m in metrics)},indent=2)); print(g,axis,metrics)
