import json, math
import numpy as np
import pytest
from test_stage5dv import make,p,audit
from electrochem.extensions.activity_network import *
from verification.activity_reference import reference

def formal(top,n=60,dt=.02,L=.0006):
 q=make(top,1e-8,n,dt,L)
 for j,pair in enumerate(q.pairs):
  pair.reaction.rate_constant=p('k',[1e-8,2e-8][j],'m/s'); pair.reaction.transfer_coefficient=p('alpha',[.35,.65][j],'1')
  for key in ('start','vertex','end'): setattr(pair,key,p('E',value(getattr(pair,key),'V')-.2,'V'))
 return q

def case(top,n=60,dt=.02,L=.0006,ideal=False):
 q=formal(top,n,dt,L); ids=list(dict.fromkeys(s.species_id for pair in q.pairs for s in pair.species))
 for pair in q.pairs:
  pair.model_version=VERSION; pair.assumptions=sorted(REQUIRED); r=pair.reaction; r.potential_kind='standard'; r.kinetic_model='activity_bv'; r.activity_convention='constant_gamma_concentration_standard'
 return ActivityNetworkRequest(model_version=VERSION,pairs=q.pairs,standard_state='concentration',standard_concentration=p('standard',1000.,'mol/m3',Basis.ENVIRONMENT),quotient='product_over_reactant',waveform_reference=q.waveform_reference,activity_coefficients={i:p('gamma',1. if ideal else g,'1') for i,g in zip(ids,[2.,.5,1.5])})

@pytest.mark.parametrize('top',['chain','merge'])
def test_reference(top, tmp_path):
 q=case(top); o=run_activity_network(q); ref=reference(q,o['time_s'],o['potential_V']); metrics={}
 for k,v in ref.items():
  metrics[k]=float(np.max(abs(v-o[k]))); np.testing.assert_allclose(v,o[k],rtol=1e-8,atol=1e-12 if k in ('surface_mol_m3','surface_activities') else 1e-15)
 audit(effective_request(q),o)
 (tmp_path / f'{top}_reference.json').write_text(json.dumps(metrics, indent=2))
 np.savez_compressed(tmp_path / f'{top}_reference.npz', **ref)
@pytest.mark.parametrize('top',['chain','merge'])
def test_ideal(top):
 q=case(top,ideal=True); a=run_activity_network(q); b=run_network(formal(top));
 for k,v in b.items():
  if isinstance(v,np.ndarray): np.testing.assert_array_equal(a[k],v)
@pytest.mark.parametrize('top',['chain','merge'])
def test_equilibrium(top):
 q=case(top); E=value(q.pairs[0].start,'V')-.002
 for pair in q.pairs:
  r=pair.reaction; x,y=sorted(pair.species,key=lambda s:r.stoichiometry[s.species_id]); ax=value(x.initial_concentration,'mol/m3',Basis.ENVIRONMENT)*value(q.activity_coefficients[x.species_id],'1'); ay=value(y.initial_concentration,'mol/m3',Basis.ENVIRONMENT)*value(q.activity_coefficients[y.species_id],'1'); r.potential=p('E',E-math.log(ax/ay)*R*value(pair.temperature,'K')/(r.electrons*F),'V')
 o=run_activity_network(q); assert np.max(abs(o['reaction_flux_mol_m2_s'][1]))<1e-14; np.testing.assert_allclose(o['equilibrium_potential_V'][1],[E,E],atol=1e-12)

@pytest.mark.parametrize('top',['chain','merge'])
def test_screening(top):
 from electrochem.extensions.activity_screening import assess,inspect
 q=case(top,240,.005); d=assess(q); assert d['numerical_screening']=='PASSED_EXACT_TEST_CONFIGURATION' and d['overall_readiness']=='EXPLORATORY_ONLY' and d['solver_execution']=='NOT_RUN' and d['experimental_validity']=='NOT_VALIDATED'
 assert assess(q,startup_step=.001)['numerical_screening']=='NOT_ESTABLISHED'
 assert assess(case(top,241,.005))['numerical_screening']=='NOT_ESTABLISHED'
 q.activity_coefficients[next(iter(q.activity_coefficients))]=p('gamma',1.01,'1'); assert assess(q)['numerical_screening']=='NOT_ESTABLISHED'
