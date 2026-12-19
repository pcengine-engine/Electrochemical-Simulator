import time
from fastapi.testclient import TestClient
from electrochem.api.jobs import app
c=TestClient(app)
def payload():
 r=c.get('/v1/reference').json();return dict(raw=r['raw'],expected_sha256=r['configuration_sha256'],exploratory_consent=True,assumed_consent=True,qualification_consent=True)
def wait(k):
 for _ in range(600):
  j=c.get('/v1/jobs/'+k).json()
  if 'finished_at' in j:return j
  time.sleep(.1)
 raise AssertionError('timeout')
def test_block():
 p=payload();p['assumed_consent']=False;assert c.post('/v1/jobs',json=p).status_code==422
def test_unknown():assert c.get('/v1/jobs/missing').status_code==404
def test_actual():
 r=c.post('/v1/jobs',json=payload());assert r.status_code==202;k=r.json()['id'];assert wait(k)['state']=='succeeded';o=c.get('/v1/jobs/'+k+'/result').json();assert o['baseline_parity'] and not o['predictive_authorized'];assert c.delete('/v1/jobs/'+k).status_code==200
def test_cancel():
 k=c.post('/v1/jobs',json=payload()).json()['id'];assert c.post('/v1/jobs',json=payload()).status_code==429;assert c.post('/v1/jobs/'+k+'/cancel').status_code==200;assert wait(k)['state']=='cancelled';assert c.get('/v1/jobs/'+k+'/result').status_code==409;assert c.delete('/v1/jobs/'+k).status_code==200
