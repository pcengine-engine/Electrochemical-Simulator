import numpy as np
import pytest
from test_stage5dv import make
from electrochem.extensions.network_cv import run_network

def test_bounded_parity():
 q=make('fork',.01,60,.02,.0006); a=run_network(q); b=run_network(q,bounded=True)
 for k,v in a.items():
  if k=='profiles_mol_m3': np.testing.assert_array_equal(v[-1],b['final_profile_mol_m3'])
  elif isinstance(v,np.ndarray): np.testing.assert_array_equal(v,b[k])
  else: assert v==b[k]
 assert 'profiles_mol_m3' not in b

def test_startup():
 q=make('fork',.01,60,.02,.0006); b=run_network(q,bounded=True,startup_step=.00125); t=b['time_s']; e=b['potential_V']; assert np.all(np.diff(t)>0); assert e[0]==e[-1]==.25; assert e[np.argmin(e)]==-.25; assert np.max(np.diff(t[t<=.1]))<=.00125+1e-15; assert b['min_bulk_mol_m3']>=0

def test_guard():
 q=make('fork',.01,1920,.005,.0006)
 with pytest.raises(ValueError,match='resource budget'): run_network(q)
