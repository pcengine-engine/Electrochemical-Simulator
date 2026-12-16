"""Opt-in authenticated local diagnostics API; no solver rerun."""
import os,json,io
import numpy as np
from fastapi import HTTPException
from .secure_app import secure_app
from .scientific_results import sha
from ..diagnostic_evidence import bind

def create_app(path,token):
    app=secure_app(path,token)
    routes={r.path:r.endpoint for r in app.routes if hasattr(r,'endpoint')}
    export=routes['/v1/jobs/{key}/export/{role}/{format}']
    @app.get('/v1/jobs/{key}/diagnostics/{role}')
    def diagnostics(key:str,role:str):
        if role not in ('baseline','optimized'): raise HTTPException(404,'unknown role')
        store=app.state.store
        with store.lock:
            row=store.get(key)
            if row['state']!='succeeded': raise HTTPException(409,'result unavailable')
            try:
                response=export(key,role,'npz')
                with np.load(io.BytesIO(response.body),allow_pickle=False) as z:
                    m=json.loads(str(z['manifest_json'])); o=dict(m['metadata']); o.update({k:z[k].tolist() for k in m['arrays']})
                raw=json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False)
                if role=='baseline':
                    raw=routes['/v1/jobs/{key}/scientific/raw'](key).body.decode()
                return bind(raw,result_sha256=m['result_sha256'],configuration_sha256=m['configuration_sha256'],summary=row['result'],summary_sha256=row['result_hash'],role=role)
            except HTTPException: raise
            except Exception: raise HTTPException(503,'diagnostic evidence integrity failure')
    return app

def factory(): return create_app(os.environ.get('PHYSIMESH_JOB_DB','physimesh-jobs.sqlite3'),os.environ.get('PHYSIMESH_API_TOKEN',''))
