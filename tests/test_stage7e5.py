import os,sys,time,socket,subprocess,secrets
import httpx,pytest
from electrochem.api.secure_app import secure_app

@pytest.fixture(scope='module')
def live(tmp_path_factory):
    d=tmp_path_factory.mktemp('live'); token=secrets.token_hex(32)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    env=dict(os.environ,PHYSIMESH_API_TOKEN=token,PHYSIMESH_JOB_DB=str(d/'jobs.db'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with open(d/'server.log','w') as log:
        p=subprocess.Popen([sys.executable,'-m','uvicorn','electrochem.api.secure_app:factory','--factory','--host','127.0.0.1','--port',str(port),'--workers','1'],env=env,stdout=log,stderr=log)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',headers={'Authorization':'Bearer '+token},timeout=20) as c:
                for _ in range(200):
                    if p.poll() is not None:pytest.fail('server exited')
                    try:
                        if c.get('/v1/status').status_code==200:break
                    except httpx.TransportError:pass
                    time.sleep(.05)
                else:pytest.fail('startup timeout')
                yield c
        finally:
            p.terminate();p.wait(timeout=20)

def test_token_required(tmp_path):
    with pytest.raises(RuntimeError):secure_app(tmp_path/'x','short')

def test_auth(live):
    for path in ['/v1/status','/v1/history','/openapi.json']:
        assert live.get(path,headers={'Authorization':''}).status_code==401
        assert live.get(path,headers={'Authorization':'Bearer wrong'}).status_code==401
    assert live.get('/v1/status').headers['cache-control']=='no-store'
    assert live.get('/v1/status',headers={'Origin':'https://example.org'}).status_code==403

def test_malformed(live):
    for data in ['{}','{"raw":NaN}','{"raw":"x","raw":"y"}']:
        assert live.post('/v1/jobs',content=data,headers={'Content-Type':'application/json'}).status_code==400
    assert live.post('/v1/jobs',content='x').status_code==415
    assert live.post('/v1/jobs',content=' '*1100001,headers={'Content-Type':'application/json'}).status_code==413

def test_actual_job(live):
    r=live.get('/v1/reference').json(); p=dict(raw=r['raw'],expected_sha256=r['configuration_sha256'],exploratory_consent=True,assumed_consent=True,qualification_consent=True)
    assert live.post('/v1/jobs',json=dict(p,assumed_consent=False)).status_code==422
    a=live.post('/v1/jobs',json=p); assert a.status_code==202; k=a.json()['id']
    b=live.post('/v1/jobs',json=p); assert b.status_code==202; j=b.json()['id']
    assert live.post(f'/v1/jobs/{j}/cancel').json()['state']=='cancelled'
    deadline=time.monotonic()+120
    while time.monotonic()<deadline:
        r=live.get(f'/v1/jobs/{k}').json()
        if r['state'] not in ('queued','running'):break
        time.sleep(.2)
    assert r['state']=='succeeded',r
    assert len(r['milestones'])==5
    assert live.get(f'/v1/jobs/{k}/result').json()['predictive_authorized'] is False
    assert live.get(f'/v1/jobs/{k}/metrics/optimized').status_code==200
    assert live.get(f'/v1/jobs/{k}/export/baseline/csv').status_code==200
    assert live.get(f'/v1/jobs/{j}/result').status_code==409
