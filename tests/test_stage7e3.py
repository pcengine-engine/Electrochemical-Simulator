import hashlib,sqlite3
from fastapi.testclient import TestClient
from electrochem.api.scientific_results import create_app
from test_stage7e2_persistence import payload,wait

def test_capture_retrieve_restart(tmp_path):
 path=tmp_path/'jobs.db'
 with TestClient(create_app(path)) as c:
  k=c.post('/v1/jobs',json=payload(c)).json()['id'];assert wait(c,k)['state']=='succeeded'
  base='/v1/jobs/'+k+'/scientific';m=c.get(base).json();r=c.get(base+'/raw');o=r.json()
  assert hashlib.sha256(r.content).hexdigest()==m['result_sha256']==c.get('/v1/jobs/'+k+'/result').json()['result_sha256']
  assert m['arrays']['profiles_mol_m3']['shape']==[4001,2,100]
  assert c.get(base+'/arrays/profiles_mol_m3?start=7&count=2').json()['values']==o['profiles_mol_m3'][7:9]
  assert c.get(base+'/arrays/current_A?count=101').status_code==422
  assert c.get(base+'/arrays/current_A?start=4001').status_code==416
  assert c.get(base+'/arrays/unknown').status_code==404
  assert not m['predictive_authorized']
 with TestClient(create_app(path)) as c:
  assert c.get(base+'/raw').content==r.content
  with sqlite3.connect(path) as db:db.execute('UPDATE scientific_results SET raw=? WHERE job_id=?',('{}',k))
  assert c.get(base).status_code==503
  assert c.delete('/v1/jobs/'+k).status_code==200
  with sqlite3.connect(path) as db:assert db.execute('SELECT count(*) FROM scientific_results').fetchone()[0]==0

def test_unavailable(tmp_path):
 with TestClient(create_app(tmp_path/'jobs.db')) as c:
  assert c.get('/v1/jobs/missing/scientific').status_code==404
  p=payload(c);p['qualification_consent']=False;assert c.post('/v1/jobs',json=p).status_code==422
