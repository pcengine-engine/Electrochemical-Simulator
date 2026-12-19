import sqlite3
from fastapi.testclient import TestClient
from electrochem.api.postprocess import create_app
from test_stage7e2_persistence import payload,wait

def test_actual_postprocessing(tmp_path):
 path=tmp_path/'jobs.db'
 with TestClient(create_app(path)) as c:
  k=c.post('/v1/jobs',json=payload(c)).json()['id']; base='/v1/jobs/'+k
  assert c.get(base+'/postprocess/baseline/cv').status_code==409
  assert wait(c,k)['state']=='succeeded'
  raw=c.get(base+'/scientific/raw').json()
  for role in ('baseline','optimized'):
   url=base+'/postprocess/'+role+'/'
   def get(v):
    r=c.get(url+v);assert r.status_code==200,r.text; o=r.json();assert not o['predictive_authorized'];return o
   cv=get('cv?start=30&count=35');assert cv['series'][1]['values']==raw['current_A'][30:65]
   p=get('peaks');assert p['minimum']['current_A']==min(raw['current_A']);assert p['maximum']['current_A']==max(raw['current_A'])
   s=raw['species_ids'][0]; z=get('contour?start=30&count=35&species='+s);assert z['concentration']['values']==[v[0] for v in raw['profiles_mol_m3'][30:65]]
   assert get('profile?species='+s)['concentration']['values']==[raw['profiles_mol_m3'][0][0]]
   for v in ('flux','conservation','surface','inventory','convergence'):get(v)
   assert c.get(url+'contour').status_code==422
   assert c.get(url+'cv?count=101').status_code==422
   assert c.get(url+'cv?start=99999').status_code==416
  with sqlite3.connect(path) as db:db.execute("UPDATE binary_arrays SET data=x'00' WHERE job_id=? AND role='baseline' AND name='current_A' AND offset=0",(k,))
  assert c.get(base+'/postprocess/baseline/cv').status_code==503
