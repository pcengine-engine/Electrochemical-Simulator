import sqlite3
from fastapi.testclient import TestClient
from electrochem.api.binary_results import create_app
from test_stage7e2_persistence import payload,wait

def test_binary_roundtrip(tmp_path):
 path=tmp_path/'jobs.db'
 with TestClient(create_app(path)) as c:
  k=c.post('/v1/jobs',json=payload(c)).json()['id']; assert wait(c,k)['state']=='succeeded'
  base='/v1/jobs/'+k; raw=c.get(base+'/scientific/raw').json()
  for role in ('baseline','optimized'):
   url=base+'/solutions/'+role
   m=c.get(url).json();assert m['role']==role
   for name in m['arrays']:
    r=c.get(url+'/arrays/'+name+'?start=30&count=35');assert r.status_code==200;assert r.json()['values']==raw[name][30:65]
  assert c.get('/v1/history?state=succeeded').json()['jobs'][0]['id']==k
  assert c.get('/v1/history?state=bad').status_code==422
 with TestClient(create_app(path)) as c:
  url=base+'/solutions/optimized/arrays/current_A'
  assert c.get(url).status_code==200
  with sqlite3.connect(path) as db:db.execute("UPDATE binary_arrays SET data=x'00' WHERE job_id=? AND role='optimized' AND name='current_A' AND offset=0",(k,))
  assert c.get(url).status_code==503
  assert c.delete(base).status_code==200
  with sqlite3.connect(path) as db:assert db.execute('SELECT count(*) FROM binary_arrays').fetchone()[0]==0
