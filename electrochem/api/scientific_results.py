"""Versioned lossless baseline scientific record; no new solver authorization."""
import hashlib,json,os
import numpy as np
from fastapi import HTTPException
from fastapi.responses import Response
from ..general_cv import CVRequest, VERSION
from .service import FLAGS

def sha(raw):return hashlib.sha256(raw.encode()).hexdigest()
UNITS={'time_s':'s','potential_V':'V','current_A':'A','reaction_flux_mol_m2_s':'mol/m2/s','surface_mol_m3':'mol/m3','profiles_mol_m3':'mol/m3','inventory_mol':'mol','balance_residual_mol':'mol','roundoff_added_mol':'mol','x_m':'m'}
def validate(raw,summary,configuration):
    if sha(raw)!=summary['result_sha256']:raise ValueError('solver digest mismatch')
    o=json.loads(raw)
    if sha(o['configuration_json'])!=configuration or o['model_version']!=VERSION or o['validation_level']!='NOT_VALIDATED':raise ValueError('metadata mismatch')
    q=CVRequest.from_json(o['configuration_json']); n=len(o['time_s']); g=q.grid_points
    shapes={k:(n,) for k in UNITS};shapes.update(x_m=(g,),surface_mol_m3=(n,2),profiles_mol_m3=(n,2,g),inventory_mol=(n,2),balance_residual_mol=(n,2))
    for k,shape in shapes.items():
        a=np.asarray(o[k],dtype=float)
        if a.shape!=shape or not np.isfinite(a).all():raise ValueError('invalid array '+k)
    if n<2 or not np.all(np.diff(o['time_s'])>0) or not np.all(np.diff(o['x_m'])>0):raise ValueError('invalid axes')
    if o['species_ids']!=[s.species_id for s in sorted(q.species,key=lambda s:q.reaction.stoichiometry[s.species_id])]:raise ValueError('species mismatch')
    return o,shapes

def attach(app,store):
    def load(key):
        x=store()
        with x.lock:
            r=x.get(key)
            if r['state']!='succeeded':raise HTTPException(409,'result unavailable')
            a=x.db.execute('SELECT raw,sha256 FROM scientific_results WHERE job_id=?',(key,)).fetchone()
            if a is None:raise HTTPException(404,'scientific record not captured')
            try:
                if sha(r['result'])!=r['result_hash'] or sha(a['raw'])!=a['sha256']:raise ValueError('stored digest mismatch')
                summary=json.loads(r['result']);p=json.loads(r['payload']);o,shapes=validate(a['raw'],summary,p['expected_sha256'])
            except Exception:raise HTTPException(503,'scientific record integrity failure')
            return a['raw'],o,shapes,summary,p
    @app.get('/v1/jobs/{key}/scientific')
    def manifest(key:str):
        raw,o,shapes,summary,p=load(key)
        return dict(schema_version='1.0',scope='baseline synthetic reference; not optimized profile',configuration_sha256=p['expected_sha256'],result_sha256=sha(raw),model_version=o['model_version'],species_ids=o['species_ids'],arrays={k:dict(shape=v,units=UNITS[k]) for k,v in shapes.items()},estimated_path=summary['estimated_path'],interval=summary['interval'],**FLAGS)
    @app.get('/v1/jobs/{key}/scientific/raw')
    def original(key:str):
        raw,*_=load(key)
        return Response(raw,media_type='application/json',headers={'X-Content-SHA256':sha(raw)})
    @app.get('/v1/jobs/{key}/scientific/arrays/{name}')
    def array(key:str,name:str,start:int=0,count:int=100):
        if name not in UNITS:raise HTTPException(404,'unknown array')
        if start<0 or not 1<=count<=100:raise HTTPException(422,'invalid slice')
        raw,o,shapes,_,_=load(key)
        if start>=shapes[name][0]:raise HTTPException(416,'slice outside array')
        return dict(name=name,units=UNITS[name],start=start,shape=shapes[name],values=o[name][start:start+count],result_sha256=sha(raw),**FLAGS)

def create_app(path):
    from .persistent_jobs import create_app as base
    return base(path,scientific=True)
