"""Local opt-in API; no legacy solver bypass or predictive authorization."""
import json, re, threading
from dataclasses import asdict
from fastapi import FastAPI, Request, HTTPException
from starlette.concurrency import run_in_threadpool
from ..orchestration.interpretation import interpret, pairs
from ..orchestration.reference_cv_authorization import reference_request, authorize_reference_cv
from ..orchestration.integrated_qualification import qualify

app=FastAPI(title='PHYSIMESH bounded scientific API',version='1.0',docs_url=None,redoc_url=None)
MAX_BODY=1_100_000
slot=threading.BoundedSemaphore(1)
FLAGS=dict(experimental_validity='NOT_VALIDATED',predictive_authorized=False)

async def body(request, fields):
    if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/json':
        raise HTTPException(415,'JSON required')
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>MAX_BODY: raise HTTPException(413,'request too large')
        data.extend(chunk)
    try:
        obj=json.loads(data.decode('utf-8'),object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if type(obj) is not dict or set(obj)!=set(fields): raise ValueError()
        for k,t in fields.items():
            if type(obj[k]) is not t: raise ValueError()
    except (ValueError,UnicodeError,RecursionError): raise HTTPException(400,'invalid request envelope')
    return obj

@app.get('/v1/status')
def status(): return dict(api_version='1.0',scope='exact synthetic reference only',**FLAGS)

@app.get('/v1/reference')
def reference():
    q=interpret(reference_request())
    return dict(raw=q.normalized_request_json,configuration_sha256=q.configuration_sha256,synthetic=True,**FLAGS)

@app.post('/v1/interpret')
async def interpretation(request:Request):
    p=await body(request,dict(raw=str,format=str))
    if p['format'] not in ('json','yaml','text'): raise HTTPException(400,'unsupported format')
    q=await run_in_threadpool(interpret,p['raw'],p['format'])
    return asdict(q)

FIELDS=dict(raw=str,expected_sha256=str,exploratory_consent=bool,assumed_consent=bool,qualification_consent=bool)

def execute(p):
    if not slot.acquire(blocking=False): raise HTTPException(429,'worker busy')
    try:
        if not re.fullmatch('[0-9a-f]{64}',p['expected_sha256']): raise HTTPException(400,'invalid fingerprint')
        a=authorize_reference_cv(p['raw'],expected_sha256=p['expected_sha256'],exploratory_consent=p['exploratory_consent'],assumed_consent=p['assumed_consent'])
        if a.status!='EXPLORATORY_READY' or p['qualification_consent'] is not True: raise HTTPException(422,'scientific authorization blocked')
        out=qualify(**p)
        if out.get('status')!='BOUNDED_INTEGRATION_PASS': raise HTTPException(503,'qualification did not pass')
        return dict(out,**FLAGS)
    finally: slot.release()

@app.post('/v1/qualify')
async def qualification(request:Request):
    p=await body(request,FIELDS)
    return await run_in_threadpool(execute,p)
