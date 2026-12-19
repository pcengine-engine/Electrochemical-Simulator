import json,os
from pathlib import Path
import numpy as np
import pytest
from test_stage5c import fixture,p
from electrochem.extensions.multi_cv import run_multi_cv,run_activity_cv,F,value
OUT=Path(os.environ.get('STAGE5CV_OUTPUT','/tmp/stage5cv_outputs'))
def make(n,dt,count,ideal=False,length=600e-6):
 q=fixture(n,dt); template=q.couples[1]; q.couples=q.couples[:min(count,2)]
 for j in range(2,count):
  c=type(template).from_json(template.to_json()); r=c.request; r.reaction.reaction_id=f'pair_{j}'; mapping={s.species_id:f'pair_{j}_{s.species_id}' for s in r.species}; r.reaction.stoichiometry={mapping[k]:v for k,v in r.reaction.stoichiometry.items()}; r.activity_coefficients={mapping[k]:v for k,v in r.activity_coefficients.items()}
  for s in r.species: s.species_id=mapping[s.species_id]
  r.reaction.potential=p('E',-.07+.015*j,'V'); q.couples.append(c)
 for c in q.couples:
  r=c.request; r.length=p('L',length,'m')
  if ideal: r.activity_coefficients={s.species_id:p('gamma',1.,'1') for s in r.species}
 return q
def audit(q,o):
 t=o['time_s']; rs=o['reactions']; np.testing.assert_array_equal(o['current_A'],np.sum([r['current_A'] for r in rs.values()],axis=0)); scale=0.; metrics={}
 for c in q.couples:
  r=c.request; rid=r.reaction.reaction_id; a=rs[rid]; inv=a['inventory_mol']; delta=inv-inv[0]; A=value(r.area,'m2'); n=r.reaction.electrons; extent=np.r_[0.,np.cumsum(A*a['reaction_flux_mol_m2_s'][1:]*np.diff(t))]; charge=np.r_[0.,np.cumsum(a['current_A'][1:]*np.diff(t))]; z=np.array([next(s.charge for s in r.species if s.species_id==i) for i in a['species_ids']]); nu=np.array([r.reaction.stoichiometry[i] for i in a['species_ids']]); inventory=sum(inv[0]); bound=F*n*inventory; scale+=bound
  m=dict(inventory=float(np.max(abs(delta-extent[:,None]*nu))/inventory),charge=float(np.max(abs(charge+n*F*extent))/bound),ionic=float(np.max(abs(charge-F*(delta@z)))/bound),minimum=float(min(a['profiles_mol_m3'].min(),a['surface_mol_m3'].min())))
  assert all(np.isfinite(v) for v in m.values()); assert max(m[k] for k in ('inventory','charge','ionic'))<1e-7 and m['minimum']>=0; np.testing.assert_array_equal(a['species_flux_mol_m2_s'],a['reaction_flux_mol_m2_s'][:,None]*nu); metrics[rid]=m
 Q=np.r_[0.,np.cumsum(o['current_A'][1:]*np.diff(t))]; metrics['total_charge']=float(max(abs(Q-o['ionic_charge_change_C']))/scale); assert metrics['total_charge']<1e-7
 return metrics
def save(name,q,o,metrics):
 OUT.mkdir(parents=True,exist_ok=True); (OUT/(name+'.json')).write_text(q.to_json()); (OUT/(name+'_audit.json')).write_text(json.dumps(metrics,indent=2)); arrays={k:v for k,v in o.items() if isinstance(v,np.ndarray)}
 for rid,r in o['reactions'].items(): arrays.update({rid+'__'+k:v for k,v in r.items() if isinstance(v,np.ndarray) and v.dtype!=object})
 np.savez_compressed(OUT/(name+'.npz'),**arrays)
@pytest.mark.parametrize('ideal',[True,False])
def test_domain(ideal):
 runs=[]; label='ideal' if ideal else 'nonideal'
 for n in (120,240,480):
  q=make(n,.01,2,ideal,n*2.5e-6); o=run_multi_cv(q); save(f'{label}_{n}',q,o,audit(q,o)); runs.append(o)
 metrics={}
 for key in ('total','synthetic_pair','second'):
  metrics[key]=[]
  for a,b in zip(runs,runs[1:]):
   np.testing.assert_array_equal(a['time_s'],b['time_s']); x=a['current_A'] if key=='total' else a['reactions'][key]['current_A']; y=b['current_A'] if key=='total' else b['reactions'][key]['current_A']; E=b['potential_V']; m=dict(l2=float(np.linalg.norm(x-y)/np.linalg.norm(y)),linf=float(max(abs(x-y))/max(abs(y))),cathodic=float(abs(min(x)-min(y))/abs(min(y))),anodic=float(abs(max(x)-max(y))/abs(max(y))),peak_potential_V=float(max(abs(E[np.argmin(x)]-E[np.argmin(y)]),abs(E[np.argmax(x)]-E[np.argmax(y)]))),peaks_A=[[float(min(x)),float(max(x))],[float(min(y)),float(max(y))]]); metrics[key].append(m)
  m=metrics[key][-1]; assert m['l2']<.01 and m['linf']<.02 and max(m['cathodic'],m['anodic'])<.01 and m['peak_potential_V']<=.005
 (OUT/(label+'_comparison.json')).write_text(json.dumps(metrics,indent=2))
@pytest.mark.parametrize('count',[1,2,3,8])
def test_counts(count):
 q=make(60,.02,count); o=run_multi_cv(q); m=audit(q,o); refs=[run_activity_cv(c.request) for c in q.couples]; np.testing.assert_array_equal(o['current_A'],np.sum([r['current_A'] for r in refs],axis=0))
 for c,r in zip(q.couples,refs):
  a=o['reactions'][c.request.reaction.reaction_id]
  for k in ('current_A','profiles_mol_m3','surface_mol_m3','inventory_mol'): np.testing.assert_array_equal(a[k],r[k])
 save(f'count_{count}',q,o,m)
