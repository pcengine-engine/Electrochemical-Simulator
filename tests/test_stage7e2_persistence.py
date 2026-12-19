import time,sqlite3
from fastapi.testclient import TestClient
from electrochem.api.persistent_jobs import create_app,MILESTONES,Store

def payload(c):
 r=c.get('/v1/reference').json();return dict(raw=r['raw'],expected_sha256=r['configuration_sha256'],exploratory_consent=True,assumed_consent=True,qualification_consent=True)
def wait(c,k):
 for _ in range(1400):
  j=c.get('/v1/jobs/'+k).json()
  if j['finished_at'] is not None:return j
  time.sleep(.1)
 raise AssertionError('timeout')
def test_actual_fifo_restart(tmp_path):
 path=tmp_path/'jobs.db'
 with TestClient(create_app(path)) as c:
  p=payload(c);k=c.post('/v1/jobs',json=p).json()['id'];k2=c.post('/v1/jobs',json=p).json()['id'];assert c.get('/v1/jobs/'+k2).json()['state']=='queued'
  assert c.post('/v1/jobs/'+k2+'/cancel').json()['state']=='cancelled'
  j=wait(c,k);assert j['state']=='succeeded';assert j['milestones']==list(MILESTONES);o=c.get('/v1/jobs/'+k+'/result').json();assert o['baseline_parity'] and not o['predictive_authorized']
 with TestClient(create_app(path)) as c:
  assert c.get('/v1/jobs/'+k+'/result').json()==o
  assert c.get('/v1/jobs/'+k2).json()['state']=='cancelled'
  with sqlite3.connect(path) as db:db.execute('UPDATE jobs SET result=? WHERE id=?',('{}',k))
  assert c.get('/v1/jobs/'+k+'/result').status_code==503
  assert c.delete('/v1/jobs/'+k).status_code==200

def test_recovery(tmp_path):
 path=tmp_path/'jobs.db'
 with TestClient(create_app(path)) as c:p=payload(c)
 from electrochem.api.persistent_jobs import encode
 with sqlite3.connect(path) as db:
  db.execute('INSERT INTO jobs(id,state,payload,created,events) VALUES(?,?,?,?,?)',('old','running',encode(p),time.time(),'[]'))
 with TestClient(create_app(path)) as c:
  assert c.get('/v1/jobs/old').json()['state']=='interrupted';assert c.get('/v1/jobs/old/result').status_code==409
  p['qualification_consent']=False;assert c.post('/v1/jobs',json=p).status_code==422

def test_owner(tmp_path):
 import pytest
 x=Store(tmp_path/'jobs.db')
 try:
  with pytest.raises(BlockingIOError):Store(tmp_path/'jobs.db')
 finally:x.close()

def test_queued_recovery(tmp_path):
 from electrochem.api.persistent_jobs import encode
 path=tmp_path/'jobs.db'
 with TestClient(create_app(path)) as c:p=payload(c)
 with sqlite3.connect(path) as db:
  for k in ('first','second'):db.execute('INSERT INTO jobs(id,state,payload,created,events) VALUES(?,?,?,?,?)',(k,'queued',encode(p),time.time(),'[]'))
 with TestClient(create_app(path)) as c:
  for _ in range(100):
   if c.get('/v1/jobs/first').json()['state']=='running':break
   time.sleep(.05)
  assert c.get('/v1/jobs/first').json()['state']=='running'
  assert c.get('/v1/jobs/second').json()['state']=='queued'
  assert c.post('/v1/jobs/second/cancel').json()['state']=='cancelled'
  assert c.post('/v1/jobs/first/cancel').status_code==200
  assert wait(c,'first')['state']=='cancelled'
