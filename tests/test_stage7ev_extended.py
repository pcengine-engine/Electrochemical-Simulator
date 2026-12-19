import csv, hashlib, io, json, time
from concurrent.futures import ThreadPoolExecutor
import httpx, numpy as np
from test_stage7e5 import live

def test_concurrent_http(live):
    def request(i):
        with httpx.Client(base_url=live.base_url,headers=live.headers,timeout=20) as c:
            r=c.get('/v1/status',headers={'Authorization':'Bearer invalid'} if i%2 else {})
            return r.status_code
    start=time.monotonic()
    with ThreadPoolExecutor(max_workers=8) as pool: codes=list(pool.map(request,range(64)))
    assert codes.count(200)==32 and codes.count(401)==32
    print('HTTP_BENCH',json.dumps({'requests':64,'workers':8,'seconds':time.monotonic()-start}))

def test_export_provenance(live):
    ref=live.get('/v1/reference').json(); p=dict(raw=ref['raw'],expected_sha256=ref['configuration_sha256'],exploratory_consent=True,assumed_consent=True,qualification_consent=True)
    r=live.post('/v1/jobs',json=p); assert r.status_code==202; k=r.json()['id']; base=f'/v1/jobs/{k}'
    deadline=time.monotonic()+125
    while time.monotonic()<deadline:
        state=live.get(base).json()['state']
        if state not in ('queued','running'):break
        time.sleep(.2)
    assert state=='succeeded'
    summary=live.get(base+'/result').json(); raw=live.get(base+'/scientific/raw').content
    assert hashlib.sha256(raw).hexdigest()==summary['result_sha256']; obj=json.loads(raw)
    assert hashlib.sha256(obj['configuration_json'].encode()).hexdigest()==p['expected_sha256']==summary['configuration_sha256']
    for role in ('baseline','optimized'):
        m=live.get(base+'/solutions/'+role).json(); metrics=live.get(base+'/metrics/'+role).json()
        assert metrics['result_sha256']==m['result_sha256']; assert metrics['configuration_sha256']==m['configuration_sha256']; assert metrics['predictive_authorized'] is False
        for fmt in ('csv','npz'):
            start=time.monotonic(); r=live.get(base+'/export/'+role+'/'+fmt); elapsed=time.monotonic()-start
            assert r.status_code==200 and r.headers['x-result-sha256']==m['result_sha256'] and r.headers['x-configuration-sha256']==m['configuration_sha256'] and r.headers['x-predictive-authorized']=='false'
            print('EXPORT_BENCH',json.dumps({'role':role,'format':fmt,'bytes':len(r.content),'seconds':elapsed}))
            if fmt=='npz':
                with np.load(io.BytesIO(r.content),allow_pickle=False) as z:
                    assert json.loads(str(z['manifest_json']))==m
                    for name,a in m['arrays'].items():
                        v=z[name]; assert list(v.shape)==a['shape']; assert np.isfinite(v).all()
                        assert [hashlib.sha256(np.asarray(v[i:i+32],dtype='<f8').tobytes()).hexdigest() for i in range(0,len(v),32)]==a['chunks']
                        if role=='baseline':np.testing.assert_array_equal(v,obj[name])
            else:
                rows=list(csv.DictReader(io.StringIO(r.text))); assert len(rows)==m['arrays']['time_s']['shape'][0]
                if role=='baseline':
                    for name in ('time_s','potential_V','current_A'):np.testing.assert_array_equal([float(x[name]) for x in rows],obj[name])

def test_full_timeout(tmp_path,monkeypatch):
    import sys
    from electrochem.api import persistent_jobs as m,service as s
    assert m.TIMEOUT==120
    original=m.subprocess.Popen
    # Replace only the worker workload with a deliberately stalled process.
    def stalled(args,**kwargs):
        return original(args[:5]+[sys.executable,'-c','import sys,time; sys.stdin.read(); time.sleep(180)'],**kwargs)
    monkeypatch.setattr(m.subprocess,'Popen',stalled)
    a=s.interpret(s.reference_request()); p=dict(raw=a.normalized_request_json,expected_sha256=a.configuration_sha256,exploratory_consent=True,assumed_consent=True,qualification_consent=True)
    x=m.Store(tmp_path/'timeout.db')
    try:
        start=time.monotonic(); k=x.submit(p)['id']; proc=None
        while time.monotonic()-start<135:
            with x.lock:
                r=x.get(k)
                if x.proc is not None:proc=x.proc
                if r['state']=='failed' and x.active is None:break
            time.sleep(.1)
        elapsed=time.monotonic()-start
        assert r['state']=='failed' and r['result'] is None and proc is not None and proc.poll() is not None
        assert 120<=elapsed<135
        print('TIMEOUT_BENCH',json.dumps({'seconds':elapsed,'worker_exit':proc.returncode}))
    finally:x.close()
