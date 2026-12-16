"""Local, resumable synthetic Monte Carlo campaign; no predictive authorization."""
import hashlib, json, sqlite3
from pathlib import Path
import numpy as np
from .nonlinear_uncertainty import run, FLAGS, reference_request, authorize_reference_cv, sha
from .uncertainty_qualification import sample, convergence

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)

def batch(path, raw, digest, *, consent=False, limit=8, n=128, seed=82401):
    if consent is not True or authorize_reference_cv(raw,expected_sha256=digest,exploratory_consent=True,assumed_consent=True).status!='EXPLORATORY_READY': raise ValueError('unauthorized')
    if type(limit) is not int or not 1<=limit<=16: raise ValueError('batch limit')
    design=sample(n,seed); design_id=sha(canonical([digest,n,seed,design.tolist(), 'resume.v1']))
    # Bind cached evidence to the installed scientific source, not just input values.
    source=Path(__file__).parent
    revision=hashlib.sha256()
    for p in sorted(source.rglob('*.py')):
        revision.update(str(p.relative_to(source)).encode()); revision.update(hashlib.sha256(p.read_bytes()).digest())
    design_id=sha(design_id+revision.hexdigest())
    with sqlite3.connect(path,timeout=1) as db:
        db.execute('CREATE TABLE IF NOT EXISTS samples (design TEXT, idx INTEGER, raw TEXT, digest TEXT, PRIMARY KEY(design,idx))')
        def load():
            rows={}
            for i,r,h in db.execute('SELECT idx,raw,digest FROM samples WHERE design=?',(design_id,)):
                if sha(r)!=h or not -1<=i<n: raise ValueError('corrupt evidence')
                o=json.loads(r); expected=np.ones(6) if i==-1 else design[i]
                if o['factors']!=expected.tolist() or not o['physics']['passed'] or sha(o['configuration_json'])!=o['configuration_sha256']: raise ValueError('invalid evidence')
                rows[i]=o
            return rows
        rows=load(); added=0
        for i in range(-1,n):
            if i in rows: continue
            if added>=limit: break
            o=run(np.ones(6) if i==-1 else design[i]); r=canonical(o)
            db.execute('INSERT INTO samples VALUES (?,?,?,?)',(design_id,i,r,sha(r))); db.commit(); added+=1
        rows=load(); count=len(rows)-int(-1 in rows)
        out=dict(design=design_id,completed=count,target=n,new_runs=added,**FLAGS,status='PARTIAL' if count<n else 'COMPLETE')
        if count==n and n>=128: out['screen']=convergence([rows[i]['metrics'] for i in range(n)],rows[-1]['metrics'])
        return out
