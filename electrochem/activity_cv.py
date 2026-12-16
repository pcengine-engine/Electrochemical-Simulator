"""Explicit constant-activity-coefficient homogeneous CV; no property resolution."""
from dataclasses import dataclass
import math
import numpy as np
from .general_cv import CVRequest, ASSUMPTIONS, value, source_ok
from .domain.schemas import ParameterRecord, Basis
from .model import F,R,waveform,diffusion_matrix
from .numerical import face_kinetics,check_positivity

VERSION='cv.single_pair.activity.1'
REQUIRED=(ASSUMPTIONS-{'concentration_formal_potential'})|{'constant_activity_coefficients','concentration_standard_state'}

@dataclass(kw_only=True)
class ActivityCVRequest(CVRequest):
    standard_state: str
    standard_concentration: ParameterRecord
    quotient: str
    waveform_reference: str
    activity_coefficients: dict[str,ParameterRecord]

def nernst(E0,beta,a,b):
    if not all(math.isfinite(v) for v in (E0,beta,a,b)) or min(beta,a,b)<=0:
        raise ValueError('Nernst requires positive finite activities and thermal factor')
    e=E0+(math.log(a)-math.log(b))/beta
    if not math.isfinite(e): raise ValueError('unrepresentable equilibrium potential')
    return e

def run_activity_cv(request: ActivityCVRequest):
    """Explicit opt-in; invalid/unsupported requests raise ValueError, never fall back."""
    q=ActivityCVRequest.from_json(request.to_json()); r=q.reaction
    if q.model_version!=VERSION: raise ValueError('unsupported model version')
    if not REQUIRED<=set(q.assumptions) or "concentration_formal_potential" in q.assumptions: raise ValueError('missing model assumptions')
    if r.kinetic_model!='activity_bv' or r.activity_convention!='constant_gamma_concentration_standard' or r.potential_kind!='standard': raise ValueError('unsupported kinetics/activity/potential convention')
    if not r.reaction_id.strip() or not r.reference_electrode.strip() or not source_ok(r.source) or r.electrons is None: raise ValueError('unresolved reaction metadata')
    if len(q.species)!=2 or r.stoichiometry is None or set(r.stoichiometry)!= {s.species_id for s in q.species} or sorted(r.stoichiometry.values())!=[-1,1]: raise ValueError('only single 1:1 redox pair supported')
    a,b=sorted(q.species,key=lambda s:r.stoichiometry[s.species_id])
    if a.phase!=b.phase: raise ValueError('only one homogeneous phase supported')
    for s in (a,b):
        if s.identity_state not in ('user_confirmed','registry_confirmed') or not source_ok(s.identity_source) or s.charge is None: raise ValueError('unresolved species identity or charge')
    T=value(q.temperature,'K',positive=True); A=value(q.area,'m2',positive=True); L=value(q.length,'m',positive=True)
    D=[value(s.diffusivity,'m2/s',positive=True) for s in (a,b)]
    C=[value(s.initial_concentration,'mol/m3',Basis.ENVIRONMENT,nonnegative=True) for s in (a,b)]
    if sum(C)<=0: raise ValueError('empty redox inventory')
    E0=value(r.potential,'V'); k=value(r.rate_constant,'m/s',positive=True); alpha=value(r.transfer_coefficient,'1')
    if not 0<alpha<1: raise ValueError('invalid transfer coefficient')
    start,vertex,end=[value(p,'V') for p in (q.start,q.vertex,q.end)]
    rate=value(q.scan_rate,'V/s',positive=True); dt=value(q.time_step,'s',positive=True)
    if not (start==end and start!=vertex and 2<=q.grid_points<=20000 and 1<=q.cycles<=100): raise ValueError('unsupported waveform or grid')
    if 2*q.cycles*max(2,math.ceil(abs(start-vertex)/rate/dt))>100000: raise ValueError('step budget exceeded')
    if q.grid_points * (2*q.cycles*max(2,math.ceil(abs(start-vertex)/rate/dt))+1)>5000000: raise ValueError('profile budget exceeded')
    n=q.grid_points; dx=L/n; beta=r.electrons*F/(R*T)
    if q.standard_state!='concentration' or q.quotient!='product_over_reactant' or q.waveform_reference!=r.reference_electrode:
        raise ValueError('unsupported standard state, quotient or potential reference')
    if set(q.activity_coefficients)!={a.species_id,b.species_id}: raise ValueError('missing or extra activity coefficients')
    cstd=value(q.standard_concentration,'mol/m3',Basis.ENVIRONMENT,positive=True)
    if cstd!=1000.: raise ValueError('only 1 mol/L concentration standard state supported')
    gamma=[value(q.activity_coefficients[s.species_id],'1',positive=True) for s in (a,b)]
    if not math.isfinite(beta) or beta<=0: raise ValueError('invalid thermal factor')
    # Exact algebraic reduction of activity BV with constant gamma, not a fallback.
    loga,logb=map(math.log,gamma)
    effective_E=E0+(loga-logb)/beta
    try: effective_k=math.exp(math.log(k)+(1-alpha)*loga+alpha*logb) if gamma!=[1.,1.] else k
    except OverflowError as exc: raise ValueError('unrepresentable kinetic coefficient') from exc
    if not math.isfinite(effective_E) or not math.isfinite(effective_k) or effective_k<=0: raise ValueError('unrepresentable activity kinetics')
    trace=waveform({'cv':{'start_V':start,'vertex_V':vertex,'end_V':end,'scan_rate_V_s':rate,'cycles':q.cycles},'numerics':{'time_step_s':dt}})
    c=np.array([np.full(n,x) for x in C]); initial=c.sum(axis=1)*A*dx; extent=0.; cache={}; profiles=[]; surface=[]; fluxes=[]; inventories=[]; errors=[]; corrections=[]; prev=trace[0,0]
    for t,E in trace:
        h=float(t-prev); prev=t; flux=0.; sf=c[:,0].copy(); added=0.
        if h>0:
            if h not in cache:
                src=np.zeros(n); src[0]=h/dx
                lu=[diffusion_matrix(d,dx,h,n) for d in D]; cache[h]=(lu,[l.solve(src) for l in lu])
            lu,response=cache[h]; base=[l.solve(v) for l,v in zip(lu,c)]
            flux,ca,cb,_=face_kinetics(base[0][0],base[1][0],response[0][0]+dx/(2*D[0]),response[1][0]+dx/(2*D[1]),effective_k,1.,alpha,beta,E-effective_E)
            sf=np.array([ca,cb]); extent+=flux*A*h
            for i,sign in enumerate((-1,1)):
                c[i],_,_,correction=check_positivity(base[i]+sign*response[i]*flux,sum(C)); added+=correction*A*dx
        inv=c.sum(axis=1)*A*dx; error=inv-initial-np.array([-extent,extent]); errors.append(error); corrections.append(added)
        if not np.isfinite(sf).all() or min(sf)<0 or max(abs(error))>1e-7*sum(initial): raise ValueError('numerical balance or positivity failure')
        profiles.append(c.copy()); surface.append(sf); fluxes.append(flux); inventories.append(inv)
    fluxes=np.array(fluxes)
    activities=np.array(surface)*np.array(gamma)/cstd
    if not np.isfinite(activities).all(): raise ValueError('nonfinite activities')
    equilibrium=[nernst(E0,beta,*v) if min(v)>0 else None for v in activities]
    return {'surface_activities':activities,'equilibrium_potential_V':equilibrium,'model_version' :VERSION,'validation_level':'NOT_VALIDATED','configuration_json':q.to_json(),'species_ids':[a.species_id,b.species_id],'time_s':trace[:,0],'potential_V':trace[:,1],'current_A':-r.electrons*F*A*fluxes,'reaction_flux_mol_m2_s':fluxes,'surface_mol_m3':np.array(surface),'profiles_mol_m3':np.array(profiles),'inventory_mol':np.array(inventories),'balance_residual_mol':np.array(errors),'roundoff_added_mol':np.array(corrections),'x_m':(np.arange(n)+.5)*dx}
