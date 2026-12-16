"""Read-only job presentation and bounded scientific result retrieval."""
import math,time,re
MILESTONES=('authorization_verified','solver_completed','physics_verified','convergence_verified','refinement_completed')
ACTIVE=('queued','running','cancelling')
TERMINAL=('succeeded','failed','cancelled','interrupted')
VIEWS=('cv','peaks','profile','contour','flux','conservation','convergence','surface','inventory')
def progress(job,now=None):
    state=job['state']; events=job['milestones']; start=job['created_at']; end=job['finished_at']
    if state not in ACTIVE+TERMINAL or events!=list(MILESTONES[:len(events)]) or len(events)>5: raise ValueError('Invalid job status')
    if state=='succeeded' and len(events)!=5: raise ValueError('Incomplete successful job')
    if job.get('predictive_authorized') is not False or job.get('experimental_validity')!='NOT_VALIDATED': raise ValueError('Invalid scientific flags')
    elapsed=(end if end is not None else (time.time() if now is None else now))-start
    if not math.isfinite(elapsed): raise ValueError('Invalid elapsed time')
    return dict(state=state,elapsed_s=max(0,elapsed),completed=len(events),milestones=[(m,m in events) for m in MILESTONES],active=state in ACTIVE,message={'failed':'Backend execution failed; timeout or scientific failure is not distinguished by this API.','interrupted':'Backend restart interrupted execution.','cancelled':'Job cancelled.','succeeded':'Stored numerical results available; not experimentally validated.'}.get(state,'Awaiting backend milestones.'))
def view(api,key,role,name,start=0,count=100,species=None):
    if not re.fullmatch('[0-9a-f]{32}',key) or role not in ('baseline','optimized') or name not in VIEWS: raise ValueError('Invalid result selection')
    if type(start) is not int or type(count) is not int or start<0 or not 1<=count<=100: raise ValueError('Invalid slice')
    params=dict(start=start,count=count)
    if species is not None: params['species']=species
    r=api.request('GET',f'/v1/jobs/{key}/postprocess/{role}/{name}',params=params).json()
    if r.get('role')!=role or r.get('view')!=name or r.get('predictive_authorized') is not False or r.get('experimental_validity')!='NOT_VALIDATED': raise ValueError('Invalid result metadata')
    return r
