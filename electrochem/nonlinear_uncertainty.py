"""Fixed synthetic nonlinear study, not an execution authorization for real materials."""
import json, math, os, sys, tempfile, subprocess
import numpy as np
from .sensitivity import sha, elasticity, reference_request, authorize_reference_cv, audit, run_general_cv, analyze, Evidence, Source, Uncertainty
from .general_cv import CVRequest
POLICY='synthetic-cv.nonlinear.v1'
NAMES=('area','rate_constant','oxidized_diffusivity','reduced_diffusivity','initial_oxidized_concentration','transfer_coefficient')
FLAGS=dict(experimental_validity='NOT_VALIDATED',predictive_authorized=False)

def run(factors,level=(100,.1)):
    q=reference_request(); f=np.asarray(factors,float)
    if f.shape!=(6,) or not np.isfinite(f).all() or np.any(f<.95) or np.any(f>1.05): raise ValueError('outside fixed synthetic box')
    if level not in ((100,.1),(200,.1),(100,.05),(200,.05)): raise ValueError('unsupported numerical level')
    ps=(q.area,q.reaction.rate_constant,q.species[0].diffusivity,q.species[1].diffusivity,q.species[0].initial_concentration,q.reaction.transfer_coefficient)
    for p,x in zip(ps,f):
        if x==1: continue
        p.quantity.value*=float(x); p.evidence=Evidence.ASSUMED; p.uncertainty=Uncertainty()
        p.source=Source(source_id=POLICY,locator='fixed hypothetical box',method='joint perturbation',version='1',conditions=p.source.conditions.copy()); p.limitations=['synthetic only; not a qualified property estimate']
    q.grid_points=level[0]; q.time_step.quantity.value=level[1]; q=CVRequest.from_json(q.to_json())
    o=run_general_cv(q); a=audit(q,o)
    if not a['passed']: raise ValueError('physics audit failed')
    t,e,i=(o[k] for k in ('time_s','potential_V','current_A')); m=analyze(t,e,i)
    y=[float(-min(i)),float(max(i)),m['charge_recovery_ratio']]
    if any(v is None or not math.isfinite(v) or v<=0 for v in y): raise ValueError('undefined positive metric')
    return dict(factors=f.tolist(),level=level,metrics=y,configuration_json=q.to_json(),configuration_sha256=sha(q.to_json()),result_sha256=sha(json.dumps(o,default=lambda x:x.tolist(),sort_keys=True,allow_nan=False)),physics=a)

def summarize(y):
    y=np.asarray(y,float)
    if y.ndim!=2 or len(y)<2 or not np.isfinite(y).all(): raise ValueError('invalid sample')
    return dict(mean=y.mean(0).tolist(),std=y.std(0,ddof=1).tolist(),mean_standard_error=(y.std(0,ddof=1)/np.sqrt(len(y))).tolist(),quantiles=np.quantile(y,[.05,.5,.95],axis=0).tolist(),sample_min=y.min(0).tolist(),sample_max=y.max(0).tolist())

def campaign(raw,digest):
    if authorize_reference_cv(raw,expected_sha256=digest,exploratory_consent=True,assumed_consent=True).status!='EXPLORATORY_READY': raise ValueError('unauthorized')
    rows=[]; one=np.ones(6)
    def r(f,level=(100,.1)):
        x=run(f,level); rows.append(x); return np.array(x['metrics'])
    base=r(one); jac={}
    for level in ((100,.1),(200,.1),(100,.05)):
        cols=[]
        for j in range(6):
            lo=one.copy(); hi=one.copy(); lo[j]=.975; hi[j]=1.025
            cols.append(np.log(r(hi,level)/r(lo,level))/np.log(1.025/.975))
        jac[str(level)]=np.array(cols).T.tolist()
    rng=np.random.default_rng(82401); factors=rng.uniform(.95,1.05,(32,6)); ys=np.array([r(f) for f in factors]); corners=np.array([r(np.full(6,x)) for x in (.95,1.05)])
    j=np.array(jac[str((100,.1))]); linear=base*(1+(factors-1)@j.T)
    witnesses=[]
    for f in (one,factors[0],factors[-1]):
        a=r(f); b=r(f,(200,.05)); witnesses.append((np.abs(b-a)/a).tolist())
    return dict(policy=POLICY,status='SYNTHETIC_NONLINEAR_STUDY_COMPLETE',**FLAGS,parameters=NAMES,outputs=['cathodic_peak_magnitude_A','anodic_peak_A','charge_recovery_ratio'],seed=82401,sample_count=32,baseline=base.tolist(),jacobians=jac,space_difference=np.abs(np.array(jac[str((200,.1))])-j).tolist(),time_difference=np.abs(np.array(jac[str((100,.05))])-j).tolist(),monte_carlo=summarize(ys),prefix16=summarize(ys[:16]),linear_same_samples=summarize(linear),max_relative_linear_error=np.max(np.abs(ys-linear)/ys,axis=0).tolist(),diagonal_corner_metrics=corners.tolist(),combined_refinement_relative_difference=witnesses,runs=rows,limitations=['independent hypothetical uniform factors, not measured distributions','32 samples: exploratory, tail and sampling convergence not established','sample extrema and two diagonal corners are not rigorous bounds','numerical witnesses limited to three configurations; domain convergence not established','model discrepancy and experimental uncertainty unknown'])

def study(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,nonlinear_consent=False):
    out=dict(policy=POLICY,status='BLOCKED',**FLAGS)
    if nonlinear_consent is not True or authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent).status!='EXPLORATORY_READY': return out
    try:
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,'result.json'); env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            subprocess.run([sys.executable,'-m','electrochem.orchestration.worker_guard',str(os.getpid()),'prlimit','--as=2147483648:2147483648','--',sys.executable,'-m','electrochem.nonlinear_uncertainty',p],input=json.dumps([raw,expected_sha256]),text=True,check=True,timeout=240,env=env,capture_output=True)
            with open(p) as f: return json.load(f)
    except Exception as e: return dict(out,status='FAILED',reason=type(e).__name__)
if __name__=='__main__':
    with open(sys.argv[1],'w') as f: json.dump(campaign(*json.load(sys.stdin)),f,allow_nan=False)
