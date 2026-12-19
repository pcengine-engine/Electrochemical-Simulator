import json, math
from decimal import Decimal, localcontext
import numpy as np
import pytest
from test_stage5dv import make,p
from test_stage5d import fixture
from electrochem.extensions.startup_readiness import diagnose_startup,run_with_readiness
from electrochem.extensions.network_cv import run_network
from electrochem.general_cv import value,Basis

@pytest.mark.parametrize('top',['chain','fork','merge'])
def test_decimal_reference(top):
 q=make(top); d=diagnose_startup(q); currents=[]
 with localcontext() as ctx:
  ctx.prec=60
  D=lambda x:Decimal(str(x))
  for pair,row in zip(q.pairs,d['reactions']):
   r=pair.reaction; a,b=sorted(pair.species,key=lambda s:r.stoichiometry[s.species_id]); n=D(r.electrons); eta=n*D('96485.33212')*(D(value(pair.start,'V'))-D(value(r.potential,'V')))/(D('8.314462618')*D(value(pair.temperature,'K'))); al=D(value(r.transfer_coefficient,'1')); k=D(value(r.rate_constant,'m/s')); f=k*D(value(a.initial_concentration,'mol/m3',Basis.ENVIRONMENT))*(-al*eta).exp(); rev=k*D(value(b.initial_concentration,'mol/m3',Basis.ENVIRONMENT))*((1-al)*eta).exp(); flux=f-rev; I=-n*D('96485.33212')*D(value(pair.area,'m2'))*flux; currents.append(I)
   assert row['startup_flux_mol_m2_s']==pytest.approx(float(flux),rel=1e-12); assert row['startup_current_A']==pytest.approx(float(I),rel=1e-12)
  assert d['startup_current_A']==pytest.approx(float(sum(currents)),rel=1e-12)
 assert d['initial_output_current_A']==0 and d['solver_execution']=='NOT_RUN'

def test_scales():
 q=make('fork',.01,240,.005,.0006); d=diagnose_startup(q); assert d['numerical_status']=='NUMERICALLY_UNRESOLVED'; assert d['cell_size_m']==pytest.approx(2.5e-6)
 for r in d['reactions']:
  for x in r['directions']:
   D=x['diffusivity_m2_s']; k=x['k_eff_m_s']; assert x['tau_s']==pytest.approx(D/k**2); assert x['diffusion_length_m']==pytest.approx(math.sqrt(D*d['first_step_s'])); assert x['dx_over_kinetic_length']==pytest.approx(d['cell_size_m']*k/D)
 slow=diagnose_startup(make('fork',1e-6,240,.005,.0006)); assert slow['reactions'][0]['directions'][1]['tau_s']/d['reactions'][0]['directions'][1]['tau_s']==pytest.approx(1e8)
 assert diagnose_startup(make('fork',.01,1920,.00015625,.0006))['numerical_status']=='NUMERICALLY_UNRESOLVED'

def test_equilibrium_and_zero_concentration():
 q=fixture(); q.pairs=q.pairs[:1]; pair=q.pairs[0]; pair.reaction.potential=p('E',.25,'V')
 for s in pair.species:s.initial_concentration=p('C',1.,'mol/m3',Basis.ENVIRONMENT)
 assert diagnose_startup(q)['startup_current_A']==0
 pair.species[1].initial_concentration=p('C',0.,'mol/m3',Basis.ENVIRONMENT)
 assert diagnose_startup(q)['startup_current_A']<0

def test_envelope_and_parity():
 q=make('fork'); a=run_with_readiness(q); b=run_with_readiness(q,bounded=True); assert a['diagnostics']['numerical_status']==b['diagnostics']['numerical_status']=='NUMERICALLY_UNRESOLVED'; assert a['diagnostics']['solver_execution']=='COMPLETED'; assert a['diagnostics']['experimental_validity']=='NOT_VALIDATED'
 for k,v in a['scenario'].items():
  if k=='profiles_mol_m3': np.testing.assert_array_equal(v[-1],b['scenario']['final_profile_mol_m3'])
  elif isinstance(v,np.ndarray): np.testing.assert_array_equal(v,b['scenario'][k])
  else: assert v==b['scenario'][k]
 assert diagnose_startup(fixture(True,240,.005))['exact_benchmark']
 assert diagnose_startup(fixture(True,241,.005))['numerical_status']=='EXPLORATORY_ONLY'
 assert diagnose_startup(q,bounded=True,startup_step=.00125)['first_step_s']==pytest.approx(.00125)
 with pytest.raises(ValueError,match='resource budget'): run_with_readiness(make('fork',.01,1920,.005,.0006))

def test_extreme_coefficients_json():
 q=fixture(); q.pairs=q.pairs[:1]; q.pairs[0].reaction.potential=p('E',-100.,'V'); d=diagnose_startup(q); json.dumps(d,allow_nan=False); assert d['reactions'][0]['directions'][1]['k_eff_m_s'] is None; assert d['numerical_status']=='EXPLORATORY_ONLY'
