import io,csv
import numpy as np
import pytest
from fastapi.testclient import TestClient
from electrochem.api.advanced_postprocess import create_app,charges,analyze
from test_stage7e2_persistence import payload,wait

def test_charge_crossing():
 assert charges([0,2],[-1,3])==pytest.approx((2,2.25,-.25))

def test_cycle():
 a=analyze([0,1,2,3,4],[1,0,-1,0,1],[0,-2,0,2,0]);assert a['net_charge_C']==0;assert a['charge_recovery_ratio']==1;assert a['branches'][0]['minimum']['index']==1

@pytest.mark.parametrize('t,e,i',[([0,1,2],[1,0,0],[0,1,0]),([0,0,2],[1,0,1],[0,1,0]),([0,1,2],[1,0,1],[0,float('nan'),0]),([0,1,2],[1,0,2],[0,1,0])])
def test_invalid(t,e,i):
 with pytest.raises(ValueError):analyze(t,e,i)

def test_live_data(tmp_path):
 with TestClient(create_app(tmp_path/'jobs.db')) as c:
  k=c.post('/v1/jobs',json=payload(c)).json()['id'];base='/v1/jobs/'+k
  assert wait(c,k)['state']=='succeeded'
  raw=c.get(base+'/scientific/raw').json()
  for role in ('baseline','optimized'):
   r=c.get(base+'/metrics/'+role);assert r.status_code==200,r.text; a=r.json();assert a['net_charge_C']==pytest.approx(np.trapezoid(raw['current_A'],raw['time_s']),abs=1e-30);assert not a['predictive_authorized']
   r=c.get(base+'/export/'+role+'/csv');assert r.status_code==200; rows=list(csv.reader(io.StringIO(r.text)));assert len(rows)==4002;assert float(rows[1][2])==raw['current_A'][0]
   r=c.get(base+'/export/'+role+'/npz');assert r.status_code==200
   with np.load(io.BytesIO(r.content),allow_pickle=False) as z:assert np.array_equal(z['profiles_mol_m3'],raw['profiles_mol_m3'])
  r=c.get(base+'/comparison');assert r.status_code==200,r.text;assert r.json()['relative_waveform_l2']==0
  assert c.get(base+'/metrics/bad').status_code==422
  assert 'Metrics' in c.get('/openapi.json').json()['components']['schemas']
