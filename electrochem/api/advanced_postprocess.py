"""Bounded read-only scientific metrics and exports for the qualified single-cycle route."""
import csv, io, json, math
from .binary_results import CHUNK, hashbytes
from typing import Literal
import numpy as np
from fastapi import HTTPException, Response
from pydantic import BaseModel
from .postprocess import create_app as parent
from .service import FLAGS
Role=Literal['baseline','optimized']
class Sample(BaseModel):
    index:int
    time_s:float
    potential_V:float
    current_A:float
class Branch(BaseModel):
    direction:Literal['increasing','decreasing']
    start_index:int
    end_index:int
    minimum:Sample
    maximum:Sample
    net_charge_C:float
    anodic_charge_C:float
    cathodic_charge_C:float
class Metrics(BaseModel):
    schema_version:Literal['1.0']='1.0'
    role:Role
    result_sha256:str
    configuration_sha256:str
    experimental_validity:Literal['NOT_VALIDATED']='NOT_VALIDATED'
    predictive_authorized:Literal[False]=False
    cycle:int=1
    branches:list[Branch]
    net_charge_C:float
    anodic_charge_C:float
    cathodic_charge_C:float
    charge_recovery_ratio:float|None
    sampled_peak_separation_V:float|None
class Comparison(BaseModel):
    schema_version:Literal['1.0']='1.0'
    baseline_result_sha256:str
    optimized_result_sha256:str
    baseline_configuration_sha256:str
    optimized_configuration_sha256:str
    relative_waveform_l2:float|None
    max_absolute_current_difference_A:float
    net_charge_difference_C:float
    experimental_validity:Literal['NOT_VALIDATED']='NOT_VALIDATED'
    predictive_authorized:Literal[False]=False

def charges(t,i):
    # Piecewise linear current; split zero crossings exactly.
    pos=neg=0.
    for h,a,b in zip(np.diff(t),i[:-1],i[1:]):
        if a*b<0:
            f=abs(a)/(abs(a)+abs(b)); areas=(h*f*a/2,h*(1-f)*b/2)
        else: areas=(h*(a+b)/2,)
        for q in areas:
            pos+=max(q,0);neg+=min(q,0)
    return float(pos+neg),float(pos),float(neg)

def analyze(t,e,i):
    t,e,i=map(lambda x:np.asarray(x,dtype=float),(t,e,i))
    if t.ndim!=1 or t.shape!=e.shape or t.shape!=i.shape or len(t)<3 or not all(np.isfinite(x).all() for x in (t,e,i)) or not np.all(np.diff(t)>0):raise ValueError('invalid waveform')
    d=np.diff(e); turns=np.flatnonzero(np.sign(d[1:])!=np.sign(d[:-1]))+1
    if np.any(d==0) or len(turns)!=1 or not np.isclose(e[0],e[-1],rtol=0,atol=1e-12):raise ValueError('only one complete triangular cycle supported')
    def sample(j):return dict(index=int(j),time_s=t[j],potential_V=e[j],current_A=i[j])
    branches=[]
    for a,b in [(0,int(turns[0])),(int(turns[0]),len(t)-1)]:
        q,p,n=charges(t[a:b+1],i[a:b+1]); s=i[a:b+1]
        branches.append(dict(direction='increasing' if e[b]>e[a] else 'decreasing',start_index=a,end_index=b,minimum=sample(a+np.argmin(s)),maximum=sample(a+np.argmax(s)),net_charge_C=q,anodic_charge_C=p,cathodic_charge_C=n))
    q,p,n=charges(t,i); red=next(b for b in branches if b['direction']=='decreasing')['minimum']; ox=next(b for b in branches if b['direction']=='increasing')['maximum']
    return dict(branches=branches,net_charge_C=q,anodic_charge_C=p,cathodic_charge_C=n,charge_recovery_ratio=p/abs(n) if n<0 else None,sampled_peak_separation_V=abs(ox['potential_V']-red['potential_V']) if red['current_A']<0<ox['current_A'] else None)

def create_app(path):
    app=parent(path); routes={r.path:r.endpoint for r in app.routes if hasattr(r,'endpoint')}; manifest=routes['/v1/jobs/{key}/solutions/{role}']; array=routes['/v1/jobs/{key}/solutions/{role}/arrays/{name}']
    def read(key,role,name,m):
        a=m['arrays'][name]; shape=a['shape']; chunks=[]
        rows=app.state.store.db.execute('SELECT offset,data,digest FROM binary_arrays WHERE job_id=? AND role=? AND name=? ORDER BY offset',(key,role,name)).fetchall()
        if len(rows)!=len(a['chunks']) or len(rows)!=(shape[0]+CHUNK-1)//CHUNK:raise HTTPException(503,'missing chunks')
        for j,r in enumerate(rows):
            n=min(CHUNK,shape[0]-j*CHUNK)
            if r['offset']!=j*CHUNK or hashbytes(r['data'])!=r['digest'] or r['digest']!=a['chunks'][j] or len(r['data'])!=8*n*math.prod(shape[1:]):raise HTTPException(503,'array integrity failure')
            chunks.append(np.frombuffer(r['data'],dtype='<f8'))
        out=np.concatenate(chunks).reshape(shape)
        if not np.isfinite(out).all():raise HTTPException(503,'nonfinite array')
        return out
    def waveform(key,role):
        m=manifest(key,role); return m,tuple(read(key,role,n,m) for n in ('time_s','potential_V','current_A'))
    @app.get('/v1/jobs/{key}/metrics/{role}',response_model=Metrics)
    def metrics(key:str,role:Role):
        with app.state.store.lock:
            m,w=waveform(key,role)
            try: a=analyze(*w)
            except ValueError as exc:raise HTTPException(422,str(exc))
            return Metrics(role=role,result_sha256=m['result_sha256'],configuration_sha256=m['configuration_sha256'],**a)
    @app.get('/v1/jobs/{key}/comparison',response_model=Comparison)
    def comparison(key:str):
        with app.state.store.lock:
            b,(t,e,i)=waveform(key,'baseline');o,(u,f,j)=waveform(key,'optimized')
            if t[0]!=u[0] or t[-1]!=u[-1] or not np.allclose(e,np.interp(t,u,f),rtol=0,atol=1e-12):raise HTTPException(422,'incompatible waveform')
            delta=np.interp(t,u,j)-i; scale=np.linalg.norm(i)
            return Comparison(baseline_result_sha256=b['result_sha256'],optimized_result_sha256=o['result_sha256'],baseline_configuration_sha256=b['configuration_sha256'],optimized_configuration_sha256=o['configuration_sha256'],relative_waveform_l2=float(np.linalg.norm(delta)/scale) if scale else None,max_absolute_current_difference_A=float(np.max(abs(delta))),net_charge_difference_C=charges(u,j)[0]-charges(t,i)[0])
    @app.get('/v1/jobs/{key}/export/{role}/{format}')
    def export(key:str,role:Role,format:Literal['csv','npz']):
        with app.state.store.lock:
            m=manifest(key,role)
            if format=='csv':
                w=tuple(read(key,role,n,m) for n in ('time_s','potential_V','current_A')); buf=io.StringIO(); writer=csv.writer(buf);writer.writerow(['time_s','potential_V','current_A']);writer.writerows(zip(*w)); data=buf.getvalue(); mime='text/csv'
            else:
                buf=io.BytesIO(); np.savez(buf,**{n:read(key,role,n,m) for n in m['arrays']},manifest_json=np.array(json.dumps(m,allow_nan=False)));data=buf.getvalue();mime='application/octet-stream'
            return Response(data,media_type=mime,headers={'Content-Disposition':f'attachment; filename="{role}.{format}"','X-Result-SHA256':m['result_sha256'],'X-Configuration-SHA256':m['configuration_sha256'],'X-Experimental-Validity':'NOT_VALIDATED','X-Predictive-Authorized':'false'})
    return app
