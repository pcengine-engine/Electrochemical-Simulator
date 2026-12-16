"""Bounded single-process asynchronous API, opt-in separate ASGI application."""
import json, os, re, signal, subprocess, sys, tempfile, threading, time, uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from . import service as s
from ..orchestration.integrated_qualification import MEMORY, TIMEOUT

app=FastAPI(title='PHYSIMESH asynchronous local API',version='1.1')
app.include_router(s.app.router)
lock=threading.RLock()
jobs={}
MAX_JOBS=16

def public(j):
    return {k:v for k,v in j.items() if k not in ('process','cancel','result')} | s.FLAGS

def worker(j,p):
    try:
        a=s.authorize_reference_cv(p['raw'],expected_sha256=p['expected_sha256'],exploratory_consent=p['exploratory_consent'],assumed_consent=p['assumed_consent'])
        if a.status!='EXPLORATORY_READY' or not p['qualification_consent']: raise ValueError('authorization')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'result.json'
            with lock:
                if j['cancel']: return
                proc=subprocess.Popen(['prlimit',f'--as={MEMORY}:{MEMORY}','--',sys.executable,'-m','electrochem.orchestration.integrated_qualification',str(path)],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,text=True,start_new_session=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1'))
                j.update(process=proc,state='running')
            try: proc.communicate(json.dumps([a.configuration_json,p['expected_sha256']]),timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.communicate();raise
            with lock:
                if j['cancel']: return
                if proc.returncode: raise ValueError('worker failed')
                out=json.loads(path.read_text())
                if out.get('status')!='BOUNDED_INTEGRATION_PASS' or out.get('configuration_sha256')!=p['expected_sha256']:raise ValueError('qualification failed')
                j.update(result=dict(out,**s.FLAGS),state='succeeded')
    except Exception:
        with lock:
            if not j['cancel']:j.update(state='failed')
    finally:
        with lock:
            if j['cancel']:j.update(state='cancelled')
            j.pop('process',None);j['finished_at']=time.time();s.slot.release()

@app.post('/v1/jobs',status_code=202)
async def submit(request:Request):
    p=await s.body(request,s.FIELDS)
    if not re.fullmatch('[0-9a-f]{64}',p['expected_sha256']):raise HTTPException(400,'invalid fingerprint')
    a=s.authorize_reference_cv(p['raw'],expected_sha256=p['expected_sha256'],exploratory_consent=p['exploratory_consent'],assumed_consent=p['assumed_consent'])
    if a.status!='EXPLORATORY_READY' or not p['qualification_consent']:raise HTTPException(422,'scientific authorization blocked')
    if sys.platform!='linux':raise HTTPException(503,'resource enforcement unavailable')
    with lock:
        if len(jobs)>=MAX_JOBS:raise HTTPException(429,'job retention limit')
        if not s.slot.acquire(False):raise HTTPException(429,'worker busy')
        key=uuid.uuid4().hex;j=dict(id=key,state='accepted',cancel=False,created_at=time.time(),configuration_sha256=p['expected_sha256']);jobs[key]=j
        try:threading.Thread(target=worker,args=(j,p),daemon=True).start()
        except Exception:jobs.pop(key);s.slot.release();raise
        return public(j)

def get(key):
    if key not in jobs:raise HTTPException(404,'unknown job')
    return jobs[key]

@app.get('/v1/jobs/{key}')
def status(key:str):
    with lock:return public(get(key))

@app.get('/v1/jobs/{key}/result')
def result(key:str):
    with lock:
        j=get(key)
        if j['state']!='succeeded':raise HTTPException(409,'result unavailable')
        return j['result']

@app.post('/v1/jobs/{key}/cancel')
def cancel(key:str):
    with lock:
        j=get(key)
        if j['state'] in ('accepted','running'):
            j['cancel']=True;j['state']='cancelling'
            if 'process' in j:
                try:os.killpg(j['process'].pid,signal.SIGKILL)
                except ProcessLookupError:pass
        return public(j)

@app.delete('/v1/jobs/{key}')
def forget(key:str):
    with lock:
        j=get(key)
        if 'finished_at' not in j:raise HTTPException(409,'job active')
        del jobs[key];return {'deleted':True}
