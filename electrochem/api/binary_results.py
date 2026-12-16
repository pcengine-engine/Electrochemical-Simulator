"""Lossless little-endian float64 arrays, independently hashed bounded row chunks."""
import hashlib,json,math
import numpy as np
from fastapi import HTTPException
from .scientific_results import validate,UNITS,sha
from .service import FLAGS
from ..orchestration.convergence import _variant
from ..orchestration.scientific_verification import audit
from ..general_cv import CVRequest
CHUNK=32

def hashbytes(b):return hashlib.sha256(b).hexdigest()
def schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS binary_records(job_id TEXT, role TEXT, manifest TEXT, digest TEXT, PRIMARY KEY(job_id,role))')
    db.execute('CREATE TABLE IF NOT EXISTS binary_arrays(job_id TEXT, role TEXT, name TEXT, offset INTEGER, data BLOB, digest TEXT, PRIMARY KEY(job_id,role,name,offset))');db.commit()
def save(db,key,baseline,optimized,summary):
    b,_=validate(baseline,summary,summary['configuration_sha256'])
    level=tuple(summary['refinement']['selected']); q=_variant(b['configuration_json'],level)
    witness=next(r for r in summary['refinement']['runs'] if tuple(r['level'])==level)
    od=sha(optimized); cfg=sha(q.to_json())
    o,_=validate(optimized,{'result_sha256':od},cfg)
    if witness['configuration_sha256']!=cfg or not witness['physics']['passed'] or not audit(q,o)['passed'] or any(o[k]!=witness[v] for k,v in [('time_s','time'),('potential_V','potential'),('current_A','current')]):raise ValueError('optimized binding failure')
    for role,raw,obj in [('baseline',baseline,b),('optimized',optimized,o)]:
        m={'role':role,'result_sha256':sha(raw),'configuration_sha256':sha(obj['configuration_json']),'metadata':{k:v for k,v in obj.items() if k not in UNITS},'arrays':{}}
        for name in UNITS:
            a=np.asarray(obj[name],dtype='<f8'); chunks=[]
            for i in range(0,len(a),CHUNK):
                data=a[i:i+CHUNK].tobytes(); d=hashbytes(data);chunks.append(d)
                db.execute('INSERT INTO binary_arrays VALUES(?,?,?,?,?,?)',(key,role,name,i,data,d))
            m['arrays'][name]={'shape':list(a.shape),'units':UNITS[name],'dtype':'<f8','chunks':chunks}
        text=json.dumps(m,sort_keys=True,separators=(',',':'),allow_nan=False)
        db.execute('INSERT INTO binary_records VALUES(?,?,?,?)',(key,role,text,sha(text)))
def attach(app,store):
    @app.get('/v1/history')
    def history(state:str|None=None,offset:int=0,count:int=16):
        if offset<0 or not 1<=count<=16 or state not in (None,'queued','running','cancelling','succeeded','failed','cancelled','interrupted'):raise HTTPException(422,'invalid filter')
        x=store()
        with x.lock:
            rows=x.db.execute('''SELECT * FROM jobs WHERE (? IS NULL OR state=?)
                AND NOT EXISTS (SELECT 1 FROM uncertainty_jobs WHERE job_id=jobs.id)
                AND NOT EXISTS (SELECT 1 FROM generalized_jobs WHERE job_id=jobs.id)
                ORDER BY seq DESC LIMIT ? OFFSET ?''',(state,state,count,offset)).fetchall()
            return {'jobs':[x.public(r) for r in rows],**FLAGS}
    def load(x,key,role):
        if role not in ('baseline','optimized'):raise HTTPException(404,'unknown role')
        r=x.get(key)
        if r['state']!='succeeded':raise HTTPException(409,'result unavailable')
        a=x.db.execute('SELECT manifest,digest FROM binary_records WHERE job_id=? AND role=?',(key,role)).fetchone()
        if a is None:raise HTTPException(404,'binary record unavailable')
        if sha(a['manifest'])!=a['digest'] or sha(r['result'])!=r['result_hash']:raise HTTPException(503,'integrity failure')
        m=json.loads(a['manifest']); summary=json.loads(r['result'])
        expected=summary['configuration_sha256'] if role=='baseline' else next(v['configuration_sha256'] for v in summary['refinement']['runs'] if v['level']==summary['refinement']['selected'])
        if m['role']!=role or m['configuration_sha256']!=expected or sha(m['metadata']['configuration_json'])!=expected:raise HTTPException(503,'binding failure')
        return m
    @app.get('/v1/jobs/{key}/solutions/{role}')
    def manifest(key:str,role:str):
        x=store()
        with x.lock:return dict(load(x,key,role),**FLAGS)
    @app.get('/v1/jobs/{key}/solutions/{role}/arrays/{name}')
    def array(key:str,role:str,name:str,start:int=0,count:int=100):
        if name not in UNITS:raise HTTPException(404,'unknown array')
        if start<0 or not 1<=count<=100:raise HTTPException(422,'invalid slice')
        x=store()
        with x.lock:
            m=load(x,key,role); a=m['arrays'][name]; shape=a['shape']
            if start>=shape[0]:raise HTTPException(416,'outside array')
            end=min(start+count,shape[0]); first=start//CHUNK*CHUNK; values=[]
            for i in range(first,end,CHUNK):
                r=x.db.execute('SELECT data,digest FROM binary_arrays WHERE job_id=? AND role=? AND name=? AND offset=?',(key,role,name,i)).fetchone()
                n=min(CHUNK,shape[0]-i)
                if r is None or hashbytes(r['data'])!=r['digest'] or r['digest']!=a['chunks'][i//CHUNK] or len(r['data'])!=8*n*math.prod(shape[1:]):raise HTTPException(503,'array integrity failure')
                v=np.frombuffer(r['data'],dtype='<f8').reshape((n,*shape[1:]))
                if not np.isfinite(v).all():raise HTTPException(503,'nonfinite array')
                values.extend(v[max(0,start-i):min(n,end-i)].tolist())
            return dict(role=role,name=name,units=a['units'],shape=shape,start=start,values=values,result_sha256=m['result_sha256'],**FLAGS)
def create_app(path):
    from .persistent_jobs import create_app
    return create_app(path,scientific='binary')
