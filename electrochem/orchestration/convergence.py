"""Bounded synthetic numerical study; no general authorization or prediction."""
import json, hashlib, subprocess, sys, tempfile, os
import numpy as np
from .reference_cv_authorization import authorize_reference_cv
from ..general_cv import CVRequest, run_general_cv, VERSION

POLICY='reference-cv.convergence.v1'
# Three levels per axis, preserving dx for domain expansion.
LEVELS=((100,.1,1e-4),(200,.1,1e-4),(400,.1,1e-4),(100,.05,1e-4),(100,.025,1e-4),(200,.1,2e-4),(400,.1,4e-4))
AXES={'space':(0,1,2),'time':(0,3,4),'domain':(0,5,6)}
LIMIT=.01  # new study criterion, not a change to existing solver thresholds

def _hash(s): return hashlib.sha256(s.encode()).hexdigest()
def _variant(base,level):
    q=CVRequest.from_json(base); q.grid_points,dt,length=level
    q.time_step.quantity.value=dt; q.length.quantity.value=length
    return q

def _worker(raw,expected,ec,ac,sc):
    a=authorize_reference_cv(raw,expected_sha256=expected,exploratory_consent=ec,assumed_consent=ac)
    if a.status!='EXPLORATORY_READY' or sc is not True: raise ValueError('study not authorized')
    runs=[]
    for level in LEVELS:
        q=_variant(a.configuration_json,level); o=run_general_cv(q)
        t,e,i=(np.asarray(o[k]) for k in ('time_s','potential_V','current_A'))
        if o['configuration_json']!=q.to_json() or o['model_version']!=VERSION or o['validation_level']!='NOT_VALIDATED' or t.ndim!=1 or len(t)<2 or e.shape!=t.shape or i.shape!=t.shape or not all(np.isfinite(v).all() for v in (t,e,i)) or not np.all(np.diff(t)>0): raise ValueError('invalid solver output')
        runs.append(dict(level=level,configuration_sha256=_hash(q.to_json()),time=t.tolist(),potential=e.tolist(),current=i.tolist()))
    return runs

def compare(a,b):
    t=np.asarray(a['time']); u=np.asarray(b['time']); x=np.asarray(a['current']); y=np.asarray(b['current'])
    if t[0]!=u[0] or not np.isclose(t[-1],u[-1],rtol=0,atol=1e-9): raise ValueError('different time domain')
    z=np.interp(t,u,y)
    if not np.allclose(a['potential'],np.interp(t,u,b['potential']),rtol=0,atol=1e-10): raise ValueError('different waveform')
    def rel(d,s):
        if not np.isfinite(s) or s<=0: raise ValueError('undefined relative metric')
        return float(abs(d)/s)
    return dict(waveform=rel(np.linalg.norm(x-z),np.linalg.norm(z)),cathodic=rel(min(x)-min(y),abs(min(y))),anodic=rel(max(x)-max(y),abs(max(y))))

def study(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,study_consent=False):
    out=dict(policy=POLICY,status='BLOCKED',experimental_validity='NOT_VALIDATED',predictive_authorized=False,numerical_verification='NOT_ESTABLISHED')
    try:
        a=authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent)
        if a.status!='EXPLORATORY_READY' or study_consent is not True: return out
        out.update(configuration_sha256=expected_sha256,estimated_path=a.estimated_path,interval=a.interval,status='STUDY_FAILED')
        # Fixed child process, bounded wall clock; existing solver profile budget remains enforced.
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,'runs.json')
            env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            subprocess.run([sys.executable,'-m','electrochem.orchestration.convergence',p],input=json.dumps([a.configuration_json,expected_sha256,True,True,True]),text=True,check=True,timeout=90,env=env,capture_output=True)
            with open(p) as f: runs=json.load(f)
        metrics={}
        for axis,(i,j,k) in AXES.items():
            coarse,fine=compare(runs[i],runs[j]),compare(runs[j],runs[k])
            metrics[axis]=dict(coarse=coarse,fine=fine,passed=all(fine[m]<=LIMIT and fine[m]<=coarse[m] for m in fine))
        out.update(status='STUDY_COMPLETE',numerical_verification='BOUNDED_STUDY_PASS' if all(m['passed'] for m in metrics.values()) else 'UNCONVERGED',metrics=metrics,runs=runs,relative_limit=LIMIT)
    except Exception as e: out['reason']=type(e).__name__+': '+str(e)
    return out

if __name__=='__main__':
    args=json.load(sys.stdin)
    with open(sys.argv[1],'w') as f: json.dump(_worker(*args),f,allow_nan=False)
