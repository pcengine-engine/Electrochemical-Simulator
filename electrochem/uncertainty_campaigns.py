"""Persistent bounded synthetic designs; keep legacy cache revision untouched."""
import hashlib, json, sqlite3
from pathlib import Path
import numpy as np
from .uncertainty_resume import canonical, sha, authorize_reference_cv
from .uncertainty_qualification import sample, sobol, convergence
from .nonlinear_uncertainty import run, FLAGS, summarize
from .orchestration.convergence import LEVELS, AXES, _variant
from .nonlinear_uncertainty import reference_request, run_general_cv, audit, analyze

def design(kind,n=128,seed=82401,correlation=None):
    if kind=='correlated':
        if correlation is None: raise ValueError('correlation required')
        return [(f.tolist(),LEVELS[0]) for f in sample(n,seed,correlation)]
    if kind=='sobol':
        if correlation is not None: raise ValueError('independent inputs required')
        a,b=sample(n,seed),sample(n,seed+1); h=[]
        for j in range(6):
            c=a.copy(); c[:,j]=b[:,j]; h.extend(c.tolist())
        return [(f,LEVELS[0]) for f in a.tolist()+b.tolist()+h]
    if kind=='convergence': return [(np.ones(6).tolist(),l) for l in LEVELS]
    raise ValueError('unknown design')

def evaluate(f,l):
    if tuple(l)==LEVELS[0]: return run(f)
    if f!=[1.]*6 or tuple(l) not in LEVELS: raise ValueError('unsupported refinement')
    q=_variant(reference_request().to_json(),l); o=run_general_cv(q); a=audit(q,o)
    if not a['passed']: raise ValueError('audit failed')
    i=o['current_A']; m=analyze(o['time_s'],o['potential_V'],i)
    return dict(factors=f,level=l,metrics=[float(-min(i)),float(max(i)),m['charge_recovery_ratio']],configuration_json=q.to_json(),configuration_sha256=sha(q.to_json()),result_sha256=sha(json.dumps(o,default=lambda x:x.tolist(),sort_keys=True,allow_nan=False)),physics=a)

def batch(path,raw,digest,*,kind,n=128,seed=82401,correlation=None,consent=False,limit=8):
    if consent is not True or authorize_reference_cv(raw,expected_sha256=digest,exploratory_consent=True,assumed_consent=True).status!='EXPLORATORY_READY': raise ValueError('unauthorized')
    if type(limit) is not int or not 1<=limit<=16: raise ValueError('batch limit')
    d=design(kind,n,seed,correlation); root=Path(__file__).parent
    revision=sha(canonical([(str(p.relative_to(root)),hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(root.rglob('*.py'))]))
    keys=[sha(canonical([digest,revision,f,l])) for f,l in d]; added=0; rows=[]
    with sqlite3.connect(path,timeout=1) as db:
        db.execute('CREATE TABLE IF NOT EXISTS campaign_runs (key TEXT PRIMARY KEY, raw TEXT, digest TEXT)')
        for key,(f,l) in zip(keys,d):
            row=db.execute('SELECT raw,digest FROM campaign_runs WHERE key=?',(key,)).fetchone()
            if row is None:
                if added>=limit: rows.append(None); continue
                o=evaluate(f,l); r=canonical(o); db.execute('INSERT INTO campaign_runs VALUES (?,?,?)',(key,r,sha(r))); db.commit(); added+=1
            else:
                r,h=row
                if sha(r)!=h: raise ValueError('corrupt evidence')
                o=json.loads(r)
            if o['factors']!=f or not o['physics']['passed'] or sha(o['configuration_json'])!=o['configuration_sha256'] or not np.isfinite(o['metrics']).all(): raise ValueError('invalid evidence')
            rows.append(o['metrics'])
    out=dict(kind=kind,completed=sum(x is not None for x in rows),target=len(d),new_runs=added,**FLAGS)
    if out['completed']==len(d):
        y=np.asarray(rows)
        if kind=='sobol': out['indices']=sobol(y[:n],y[n:2*n],y[2*n:].reshape(6,n,-1))
        elif kind=='correlated': out['statistics']=summarize(y)
        else: out['differences']={k:[(np.abs(y[b]-y[a])/y[b]).tolist() for a,b in zip(v,v[1:])] for k,v in AXES.items()}
    return out
