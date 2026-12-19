import json,hashlib
import pytest
from fastapi.testclient import TestClient
from electrochem.api.diagnostics_app import create_app
from electrochem.scientific_diagnostics import diagnose
from electrochem.orchestration.convergence import _variant
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.general_cv import run_general_cv
from test_stage7e2_persistence import payload,wait

def test_variant():
 q=_variant(reference_request().to_json(),(200,.1,1e-4)); o=run_general_cv(q)
 raw=json.dumps({k:v.tolist() if hasattr(v,'tolist') else v for k,v in o.items()},sort_keys=True,separators=(',',':'))
 d=diagnose(raw,result_sha256=hashlib.sha256(raw.encode()).hexdigest(),configuration_sha256=hashlib.sha256(q.to_json().encode()).hexdigest())
 assert d['numerical']['physics_audit']['passed'] and not d['predictive_authorized']

def test_api(tmp_path):
 with TestClient(create_app(tmp_path/'jobs.db','x'*32)) as c:
  assert c.get('/v1/status').status_code==401
  c.headers['Authorization']='Bearer '+'x'*32
  k=c.post('/v1/jobs',json=payload(c)).json()['id']; assert wait(c,k)['state']=='succeeded'
  for role in ('baseline','optimized'):
   r=c.get(f'/v1/jobs/{k}/diagnostics/{role}'); assert r.status_code==200,r.text; d=r.json(); assert d['numerical']['role']==role and not d['predictive_authorized']
  with c.app.state.store.lock:
   c.app.state.store.db.execute('UPDATE jobs SET result_hash=? WHERE id=?',('0'*64,k)); c.app.state.store.db.commit()
  assert c.get(f'/v1/jobs/{k}/diagnostics/baseline').status_code==503
