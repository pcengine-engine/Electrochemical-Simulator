"""Opt-in integrated synthetic qualification; Linux bounded worker, no predictive approval."""
import hashlib,json,os,subprocess,sys,tempfile
from .reference_cv_authorization import authorize_reference_cv
from .dispatch import dispatch
from .convergence import _worker,AXES,compare,LIMIT
from .scientific_verification import audit
from .refinement import _search
from ..general_cv import CVRequest
POLICY='reference-cv.integrated-qualification.v1'
MEMORY=2*1024**3
TIMEOUT=120

def _execute(raw,digest, milestone=lambda name: None, capture=lambda result: None, optimized_capture=None):
    a=authorize_reference_cv(raw,expected_sha256=digest,exploratory_consent=True,assumed_consent=True)
    if a.status!='EXPLORATORY_READY': raise ValueError('authorization failed')
    milestone('authorization_verified')
    e=dispatch(raw,expected_sha256=digest,exploratory_consent=True,assumed_consent=True)
    if e.status!='EXECUTED_EXPLORATORY' or hashlib.sha256(e.result_json.encode()).hexdigest()!=e.result_sha256 or e.configuration_sha256!=digest or e.estimated_path!=a.estimated_path or e.interval!=a.interval: raise ValueError('dispatch integrity failed')
    milestone('solver_completed')
    physics=audit(CVRequest.from_json(a.configuration_json),json.loads(e.result_json))
    if physics['passed']: milestone('physics_verified')
    runs=_worker(raw,digest,True,True,True)
    convergence={}
    for axis,(i,j,k) in AXES.items():
        coarse,fine=compare(runs[i],runs[j]),compare(runs[j],runs[k])
        convergence[axis]={'coarse':coarse,'fine':fine,'passed':all(0<=fine[m]<=LIMIT and fine[m]<=coarse[m] for m in fine)}
    if all(x['passed'] for x in convergence.values()): milestone('convergence_verified')
    opt=_search(raw,digest) if optimized_capture is None else _search(raw,digest,capture=optimized_capture)
    if opt['status']=='BOUNDED_REFINEMENT_PASS': milestone('refinement_completed')
    baseline=next(r for r in opt['runs'] if tuple(r['level'])==(100,.1,1e-4))
    result=json.loads(e.result_json)
    parity=all(baseline[k]==result[v] for k,v in [('time','time_s'),('potential','potential_V'),('current','current_A')]) and baseline['configuration_sha256']==digest
    passed=physics['passed'] and all(x['passed'] for x in convergence.values()) and opt['status']=='BOUNDED_REFINEMENT_PASS' and parity
    if passed: capture(e.result_json)
    return dict(status='BOUNDED_INTEGRATION_PASS' if passed else 'INTEGRATION_FAILED',configuration_sha256=digest,result_sha256=e.result_sha256,estimated_path=a.estimated_path,interval=a.interval,physics=physics,convergence=convergence,refinement=opt,baseline_parity=parity)

def qualify(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,qualification_consent=False):
    out=dict(policy=POLICY,status='BLOCKED',experimental_validity='NOT_VALIDATED',predictive_authorized=False)
    if qualification_consent is not True:return out
    a=authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent)
    if a.status!='EXPLORATORY_READY':return out
    if sys.platform!='linux':return dict(out,reason='resource enforcement unavailable')
    try:
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,'result.json')
            env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            # Set limits before Python imports numerical libraries in worker.
            subprocess.run([sys.executable,'-m','electrochem.orchestration.worker_guard',str(os.getpid()),'prlimit',f'--as={MEMORY}:{MEMORY}','--',sys.executable,'-m',__name__,p],input=json.dumps([a.configuration_json,expected_sha256]),text=True,check=True,timeout=TIMEOUT,env=env,capture_output=True)
            with open(p) as f:out.update(json.load(f))
    except Exception as exc:out.update(status='INTEGRATION_FAILED',reason=type(exc).__name__+': '+str(exc))
    return out

if __name__=='__main__':
    import resource
    if resource.getrlimit(resource.RLIMIT_AS)!=(MEMORY,MEMORY):raise RuntimeError('memory limit absent')
    def milestone(name):
        if len(sys.argv)>2:
            with open(sys.argv[2],'a') as f: f.write(name+'\n')
    def capture(result):
        if len(sys.argv)>3:
            with open(sys.argv[3],'w') as f: f.write(result)
    def optimized_capture(result):
        import numpy as np
        with open(sys.argv[4],'w') as f: json.dump({k:v.tolist() if isinstance(v,np.ndarray) else v for k,v in result.items()},f,sort_keys=True,separators=(',',':'),allow_nan=False)
    with open(sys.argv[1],'w') as f:json.dump(_execute(*json.load(sys.stdin),milestone=milestone,capture=capture,optimized_capture=optimized_capture if len(sys.argv)>4 else None),f,allow_nan=False)
