import os,sys,time,signal,subprocess,sqlite3,socket,secrets
from pathlib import Path
import pytest,httpx
from electrochem.api.persistent_jobs import Store

@pytest.mark.skipif(sys.platform!='linux',reason='Linux fencing')
def test_parent_death(tmp_path):
    marker=tmp_path/'pid'
    code='import os,time,pathlib,sys; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)'
    parent='import subprocess,sys,os,time; subprocess.Popen([sys.executable,"-m","electrochem.orchestration.worker_guard",str(os.getpid()),sys.executable,"-c",sys.argv[1],sys.argv[2]],start_new_session=True); time.sleep(60)'
    p=subprocess.Popen([sys.executable,'-c',parent,code,str(marker)])
    try:
        for _ in range(100):
            if marker.exists():break
            time.sleep(.05)
        pid=int(marker.read_text()); p.kill();p.wait()
        for _ in range(100):
            stat=Path(f'/proc/{pid}/stat')
            if not stat.exists() or stat.read_text().split(') ')[1][0]=='Z':break
            time.sleep(.05)
        else:pytest.fail('orphan still executing')
    finally:
        if p.poll() is None:p.kill();p.wait()
        if marker.exists():
            try:os.kill(int(marker.read_text()),signal.SIGKILL)
            except ProcessLookupError:pass

def test_stale_parent_rejected():
    p=subprocess.run([sys.executable,'-m','electrochem.orchestration.worker_guard','0',sys.executable,'-c','raise SystemExit(0)'])
    assert p.returncode==125

def test_transaction_rollback(tmp_path):
    x=Store(tmp_path/'db')
    try:
        with x.lock:
            k='test'; x.db.execute("INSERT INTO jobs(id,state,payload,created,events) VALUES(?,?,?,?,?)",(k,'running','{}',0,'[]'));x.db.commit()
            x.db.execute("CREATE TRIGGER fail_commit BEFORE UPDATE OF state ON jobs BEGIN SELECT RAISE(ABORT,'injected'); END")
            with pytest.raises(sqlite3.DatabaseError):x.finish(k,'succeeded',{'ok':True},'raw')
            assert x.get(k)['state']=='running'
            assert x.db.execute('SELECT count(*) FROM scientific_results').fetchone()[0]==0
    finally:x.close()

def test_memory_limit():
    p=subprocess.run(['prlimit','--as=2147483648:2147483648','--',sys.executable,'-c','import resource,mmap; assert resource.getrlimit(resource.RLIMIT_AS)==(2147483648,2147483648);\ntry: mmap.mmap(-1,3*1024**3)\nexcept OSError: raise SystemExit(0)\nraise SystemExit(1)'],timeout=10)
    assert p.returncode==0

def test_actual_server_crash(tmp_path):
    token=secrets.token_hex(32)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    env=dict(os.environ,PHYSIMESH_API_TOKEN=token,PHYSIMESH_JOB_DB=str(tmp_path/'jobs.db'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    cmd=[sys.executable,'-m','uvicorn','electrochem.api.secure_app:factory','--factory','--host','127.0.0.1','--port',str(port),'--workers','1']
    c=httpx.Client(base_url=f'http://127.0.0.1:{port}',headers={'Authorization':'Bearer '+token},timeout=5)
    def ready(p):
        for _ in range(200):
            assert p.poll() is None
            try:
                if c.get('/v1/status').status_code==200:return
            except httpx.TransportError:pass
            time.sleep(.05)
        pytest.fail('server startup timeout')
    with open(tmp_path/'server.log','w') as log:
        p=subprocess.Popen(cmd,env=env,stdout=log,stderr=log)
        try:
            ready(p); r=c.get('/v1/reference').json(); payload=dict(raw=r['raw'],expected_sha256=r['configuration_sha256'],exploratory_consent=True,assumed_consent=True,qualification_consent=True)
            k=c.post('/v1/jobs',json=payload).json()['id']
            children=Path(f'/proc/{p.pid}/task')
            worker=None
            for _ in range(200):
                for task in children.iterdir():
                    try: ids=(task/'children').read_text().split()
                    except FileNotFoundError:continue
                    if ids:worker=int(ids[0]);break
                if not worker:
                    for entry in Path('/proc').iterdir():
                        if not entry.name.isdigit():continue
                        try: fields=(entry/'stat').read_text().split(') ')[1].split()
                        except (OSError,IndexError):continue
                        if int(fields[1])==p.pid:worker=int(entry.name);break
                if worker:break
                time.sleep(.02)
            assert worker
            p.kill();p.wait(timeout=5)
            for _ in range(200):
                try: state=Path(f'/proc/{worker}/stat').read_text().split(') ')[1][0]
                except FileNotFoundError:break
                if state=='Z':break
                time.sleep(.025)
            else:pytest.fail('worker survived server crash')
            p=subprocess.Popen(cmd,env=env,stdout=log,stderr=log);ready(p)
            assert c.get(f'/v1/jobs/{k}').json()['state']=='interrupted'
            assert c.get(f'/v1/jobs/{k}/result').status_code==409
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=20)
            c.close()

def test_timeout_worker(tmp_path,monkeypatch):
    from electrochem.api import persistent_jobs as m
    from electrochem.api.service import reference_request,interpret
    from electrochem.api import service
    raw=reference_request(); a=interpret(raw)
    p=dict(raw=a.normalized_request_json,expected_sha256=a.configuration_sha256,exploratory_consent=True,assumed_consent=True,qualification_consent=True)
    monkeypatch.setattr(m,'TIMEOUT',.05)
    x=Store(tmp_path/'db')
    try:
        k=x.submit(p)['id']
        for _ in range(200):
            with x.lock:
                r=x.get(k)
                if r['state']=='failed' and x.active is None:break
            time.sleep(.05)
        else:pytest.fail('timeout not enforced')
        assert r['result'] is None
    finally:x.close()

def test_concurrent_capacity(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from electrochem.api import service as s
    from fastapi import HTTPException
    a=s.interpret(s.reference_request()); p=dict(raw=a.normalized_request_json,expected_sha256=a.configuration_sha256,exploratory_consent=True,assumed_consent=True,qualification_consent=True)
    assert s.slot.acquire(False)
    x=Store(tmp_path/'db')
    try:
        def submit(_):
            try:return x.submit(p)['id']
            except HTTPException as e:assert e.status_code==429;return None
        with ThreadPoolExecutor(max_workers=8) as pool: ids=list(pool.map(submit,range(32)))
        assert len(set(filter(None,ids)))==16 and ids.count(None)==16
        assert x.db.execute("SELECT count(*) FROM jobs WHERE state='queued'").fetchone()[0]==16
    finally:x.close();s.slot.release()
