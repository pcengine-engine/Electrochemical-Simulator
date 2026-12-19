from electrochem.uncertainty_campaigns import *
from electrochem.orchestration.convergence import _variant
from electrochem.nonlinear_uncertainty import Evidence,Source,Uncertainty,POLICY,CVRequest
from concurrent.futures import ProcessPoolExecutor
import sys

def calc(item):
 l,j,s,h=item; f=np.ones(6);f[j]+=s*h; q=reference_request(); ps=(q.area,q.reaction.rate_constant,q.species[0].diffusivity,q.species[1].diffusivity,q.species[0].initial_concentration,q.reaction.transfer_coefficient);p=ps[j];p.quantity.value*=float(f[j]);p.evidence=Evidence.ASSUMED;p.uncertainty=Uncertainty();p.source=Source(source_id=POLICY,locator='fixed hypothetical box',method='joint perturbation',version='1',conditions=p.source.conditions.copy());p.limitations=['synthetic only; not a qualified property estimate'];q=_variant(q.to_json(),l);q=CVRequest.from_json(q.to_json());o=run_general_cv(q);a=audit(q,o);assert a['passed'];i=o['current_A'];m=analyze(o['time_s'],o['potential_V'],i);return dict(level=l,j=j,sign=s,step=h,metrics=[float(-min(i)),float(max(i)),m['charge_recovery_ratio']],configuration_json=q.to_json(),configuration_sha256=sha(q.to_json()),result_sha256=sha(json.dumps(o,default=lambda x:x.tolist(),sort_keys=True,allow_nan=False)),physics=a)
if __name__=='__main__':
 path=sys.argv[1]; items=[(l,j,s,.025) for l in LEVELS for j in range(6) for s in (-1,1)]+[(LEVELS[0],j,s,h) for h in (.05,.0125) for j in range(6) for s in (-1,1)]
 done={}
 if Path(path).exists():
  for line in Path(path).read_text().splitlines():
   r=json.loads(line);done[(tuple(r['level']),r['j'],r['sign'],r['step'])]=r
 with open(path,'a') as f,ProcessPoolExecutor(max_workers=4) as pool:
  for r in pool.map(calc,[x for x in items if x not in done]):
   f.write(json.dumps(r,allow_nan=False)+'\n');f.flush();print(r['level'],r['j'],r['sign'],r['step'],flush=True)
