"""Independent discrete-law audit of the authorized baseline; no predictive approval."""
import json, hashlib
import numpy as np
from .dispatch import dispatch
from .reference_cv_authorization import authorize_reference_cv
from ..general_cv import CVRequest, VERSION
from ..model import F, R

POLICY='reference-cv.scientific-verification.v1'
LIMIT=1e-7 # existing inventory criterion; new normalized discrete-law checks use same value

def audit(q,o):
    """Reconstruct finite-volume balances from exported profiles, not solver residuals."""
    v=lambda p:p.quantity.si_value
    A,L,T=map(v,(q.area,q.length,q.temperature)); n=q.grid_points; dx=L/n
    species=sorted(q.species,key=lambda s:q.reaction.stoichiometry[s.species_id]); r=q.reaction
    D=np.array([v(s.diffusivity) for s in species]); C=np.array([v(s.initial_concentration) for s in species]); scale=C.sum(); invscale=A*L*scale
    t,E,I,J,S,P,N,B,U,X=[np.asarray(o[k],dtype=float) for k in ('time_s','potential_V','current_A','reaction_flux_mol_m2_s','surface_mol_m3','profiles_mol_m3','inventory_mol','balance_residual_mol','roundoff_added_mol','x_m')]
    m=len(t); shapes=((m,),(m,),(m,),(m,),(m,2),(m,2,n),(m,2),(m,2),(m,),(n,))
    if m<2 or any(a.shape!=s or not np.isfinite(a).all() for a,s in zip((t,E,I,J,S,P,N,B,U,X),shapes)): raise ValueError('invalid arrays')
    if o['configuration_json']!=q.to_json() or o['model_version']!=VERSION or o['validation_level']!='NOT_VALIDATED' or o['species_ids']!=[s.species_id for s in species]: raise ValueError('metadata mismatch')
    h=np.diff(t); duration=2*abs(v(q.start)-v(q.vertex))/v(q.scan_rate)*q.cycles
    if t[0]!=0 or abs(t[-1]-duration)>1e-9 or np.any(h<=0) or np.max(h)>v(q.time_step)+1e-9: raise ValueError('invalid time')
    sign=np.array([-1.,1.]); extent=np.r_[0,np.cumsum(J[1:]*h*A)]; inv=P.sum(axis=2)*A*dx; balance=inv-C[None,:]*A*L-extent[:,None]*sign
    # Backward Euler finite-volume residual, zero outer flux.
    face=-D[None,:,None]*np.diff(P[1:],axis=2)/dx
    faces=np.concatenate((J[1:,None,None]*sign[None,:,None],face,np.zeros((m-1,2,1))),axis=2)
    residual=P[1:]-P[:-1]+h[:,None,None]*np.diff(faces,axis=2)/dx
    eta=E[1:]-v(r.potential); beta=r.electrons*F/(R*T); k=v(r.rate_constant); alpha=v(r.transfer_coefficient)
    forward=k*np.exp(-alpha*beta*eta)*S[1:,0]; reverse=k*np.exp((1-alpha)*beta*eta)*S[1:,1]
    norm=lambda a,s:float(np.max(np.abs(a))/s)
    half=abs(v(q.start)-v(q.vertex))/v(q.scan_rate); phase=np.mod(t,2*half); expected=v(q.start)+(v(q.vertex)-v(q.start))*np.minimum(phase,2*half-phase)/half
    metrics=dict(initial=norm(P[0]-C[:,None],scale),initial_surface=norm(S[0]-C,scale),initial_flux=norm(J[0],k*scale),grid=norm(X-(np.arange(n)+.5)*dx,L),waveform=norm(E-expected,abs(v(q.start)-v(q.vertex))),inventory=norm(N-inv,invscale),species_balance=norm(balance,invscale),reported_balance=norm(B-balance,invscale),faradaic=norm(I+r.electrons*F*A*J,r.electrons*F*A*k*scale),integrated_charge=norm(np.r_[0,np.cumsum(I[1:]*h)]+r.electrons*F*extent,r.electrons*F*invscale),discrete_transport=norm(residual,scale),face_transport=norm(S[1:]-P[1:,:,0]-J[1:,None]*sign*dx/(2*D),scale),kinetics=norm(J[1:]-forward+reverse,k*scale),roundoff=norm(np.cumsum(U),invscale))
    checks=dict(positive=bool(min(P.min(),S.min(),U.min())>=0),charge_stoichiometry=sum(s.charge*r.stoichiometry[s.species_id] for s in species)==-r.electrons,all_residuals=all(np.isfinite(x) and x<=LIMIT for x in metrics.values()))
    return dict(metrics=metrics,checks=checks,passed=all(checks.values()),limit=LIMIT)

def verify(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,verification_consent=False):
    out=dict(policy=POLICY,status='BLOCKED',experimental_validity='NOT_VALIDATED',predictive_authorized=False)
    if verification_consent is not True:return out
    a=authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent)
    if a.status!='EXPLORATORY_READY':return out
    try:
        e=dispatch(a.configuration_json,expected_sha256=expected_sha256,exploratory_consent=True,assumed_consent=True)
        if e.status!='EXECUTED_EXPLORATORY' or hashlib.sha256(e.result_json.encode()).hexdigest()!=e.result_sha256:raise ValueError('execution failed')
        result=audit(CVRequest.from_json(a.configuration_json),json.loads(e.result_json))
        out.update(result,status='BOUNDED_PHYSICS_PASS' if result['passed'] else 'PHYSICS_FAILED',configuration_sha256=expected_sha256,result_sha256=e.result_sha256,estimated_path=a.estimated_path,interval=a.interval)
    except Exception as exc:out.update(status='VERIFICATION_FAILED',reason=str(exc))
    return out
