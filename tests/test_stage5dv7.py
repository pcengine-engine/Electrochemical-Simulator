import json
from pathlib import Path
import pytest
import numpy as np
from test_stage5dv import make,p
from electrochem.general_cv import value,Basis
from electrochem.extensions.resolvability import assess,inspect
from electrochem.extensions.network_cv import NetworkRequest

def request(k=1e-8,off=-.2,n=240,dt=.005,L=.0006):
 q=make('fork',k,n,dt,L)
 if off:
  for pair in q.pairs:
   for key in ('start','vertex','end'): setattr(pair,key,p('E',value(getattr(pair,key),'V')+off,'V'))
 return q

@pytest.mark.parametrize('k,off',[(k,o) for k in (1e-8,1e-5,.01) for o in (0,-.2)])
def test_cases(k,off):
 d=assess(request(k,off)); passed=k==1e-8 and off==-.2
 assert d['numerical_screening']==('PASSED_EXACT_TEST_CONFIGURATION' if passed else 'FAILED')
 assert d['overall_readiness']==d['numerical_status']==('EXPLORATORY_ONLY' if passed else 'NUMERICALLY_UNRESOLVED')
 assert d['solver_execution']=='NOT_RUN' and d['physical_applicability']=='NOT_ASSESSED' and d['experimental_validity']=='NOT_VALIDATED'

@pytest.mark.parametrize('change',['grid','dt','length','rate','potential','concentration','startup','cycles'])
def test_partial_match(change):
 q=request(); kwargs={}
 if change=='grid': q=request(n=241)
 elif change=='dt': q=request(dt=.006)
 elif change=='length': q=request(L=.00061)
 elif change=='rate': q=request(k=1.01e-8)
 elif change=='potential': q=request(off=-.199)
 elif change=='startup': kwargs=dict(bounded=True,startup_step=.00125)
 elif change=='cycles':
  for pair in q.pairs: pair.cycles=2
 elif change=='concentration':
  for pair in q.pairs:
   for s in pair.species:
    if pair.reaction.stoichiometry[s.species_id]==-1: s.initial_concentration=p('C',1.01,'mol/m3',Basis.ENVIRONMENT)
 d=assess(q,**kwargs)
 assert d['resolvability_map_match'] is None
 assert d['numerical_screening']=='NOT_ESTABLISHED' and d['overall_readiness']=='EXPLORATORY_ONLY'
 assert d['experimental_validity']=='NOT_VALIDATED' and d['physical_applicability']=='NOT_ASSESSED'

def test_execution_independent():
 for q in (request(),request(.01,0)):
  pre=assess(q); a=inspect(q); b=inspect(q,bounded=True)
  for o in (a,b):
   d=o['diagnostics']; assert d['solver_execution']=='COMPLETED'
   assert {k:v for k,v in d.items() if k!='solver_execution'}=={k:v for k,v in pre.items() if k!='solver_execution'}
  np.testing.assert_array_equal(a['scenario']['current_A'],b['scenario']['current_A'])

def test_original_unmatched_resolution():
 d=assess(request(.01,0,n=241)); assert d['numerical_screening']=='NOT_ESTABLISHED' and d['overall_readiness']=='NUMERICALLY_UNRESOLVED'
