"""Bounded numerical candidate search for the exact synthetic reference only."""
import hashlib,json,os,subprocess,sys,tempfile
from .reference_cv_authorization import authorize_reference_cv
from .convergence import _variant,compare,LIMIT
from .scientific_verification import audit
from ..general_cv import run_general_cv
POLICY='reference-cv.refinement.v1'
# Each candidate has independent space, time, domain and combined witnesses.
CANDIDATES=((100,.1,1e-4),(200,.1,1e-4),(100,.05,1e-4),(200,.05,1e-4))
def witnesses(level):
 n,h,L=level
 return ((2*n,h,L),(n,h/2,L),(2*n,h,2*L),(2*n,h/2,L))
def cost(level):
 n,h,L=level
 return n*(round(400/h)+1)
def _search(raw,digest, capture=None):
 a=authorize_reference_cv(raw,expected_sha256=digest,exploratory_consent=True,assumed_consent=True)
 if a.status!='EXPLORATORY_READY': raise ValueError('unauthorized reference')
 cache={}; trials=[]; selected_output=None
 def run(level):
  nonlocal selected_output
  if level not in cache:
   if cost(level)>5000000: raise ValueError('profile budget exceeded')
   q=_variant(a.configuration_json,level); o=run_general_cv(q); p=audit(q,o)
   if capture is not None and level==candidate: selected_output=o
   cache[level]=dict(level=level,cost=cost(level),physics=p,configuration_sha256=hashlib.sha256(q.to_json().encode()).hexdigest(),time=o['time_s'].tolist(),potential=o['potential_V'].tolist(),current=o['current_A'].tolist())
  return cache[level]
 for level in sorted(CANDIDATES,key=cost):
  candidate=level
  # Retain candidate output even when previously evaluated as a witness.
  if capture is not None and level in cache: del cache[level]
  ws=witnesses(level)
  if any(cost(x)>5000000 for x in ws):
   trials.append(dict(level=level,status='BUDGET_BLOCKED')); continue
  b=run(level); refs=[run(x) for x in ws]
  metrics={k:compare(b,r) for k,r in zip(('space','time','domain','combined'),refs)}
  passed=b['physics']['passed'] and all(r['physics']['passed'] for r in refs) and all(0<=v<=LIMIT for m in metrics.values() for v in m.values())
  trials.append(dict(level=level,status='PASS' if passed else 'REJECTED',metrics=metrics))
  if passed and capture is not None: capture(selected_output)
  if passed: return dict(status='BOUNDED_REFINEMENT_PASS',selected=level,trials=trials,runs=list(cache.values()))
 return dict(status='NO_QUALIFIED_CANDIDATE',selected=None,trials=trials,runs=list(cache.values()))
def optimize(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,refinement_consent=False):
 out=dict(policy=POLICY,status='BLOCKED',experimental_validity='NOT_VALIDATED',predictive_authorized=False)
 if refinement_consent is not True:return out
 a=authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent)
 if a.status!='EXPLORATORY_READY':return out
 out.update(status='REFINEMENT_FAILED',configuration_sha256=expected_sha256,estimated_path=a.estimated_path,interval=a.interval)
 try:
  with tempfile.TemporaryDirectory() as d:
   p=os.path.join(d,'result.json'); env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
   subprocess.run([sys.executable,'-m','electrochem.orchestration.refinement',p],input=json.dumps([a.configuration_json,expected_sha256]),text=True,check=True,timeout=90,env=env,capture_output=True)
   with open(p) as f:out.update(json.load(f))
 except Exception as e:out['reason']=type(e).__name__+': '+str(e)
 return out
if __name__=='__main__':
 args=json.load(sys.stdin)
 with open(sys.argv[1],'w') as f:json.dump(_search(*args),f,allow_nan=False)
