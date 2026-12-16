"""Bounded linear concentration-form network; simultaneous implicit face solve."""
from dataclasses import dataclass
import math
import numpy as np
from ..general_cv import CVRequest, ASSUMPTIONS, value, source_ok
from ..domain.schemas import Record, Basis
from ..model import F,R,waveform,diffusion_matrix
from ..numerical import check_positivity
VERSION='cv.shared_species.formal.1'
@dataclass(kw_only=True)
class NetworkRequest(Record):
    model_version: str
    pairs: list[CVRequest]
    standard_state: str
    waveform_reference: str

def run_network(q, *, bounded=False, startup_step=None):
    if startup_step is not None and not bounded: raise ValueError("startup refinement requires bounded mode")
    q=NetworkRequest.from_json(q.to_json())
    if q.model_version!=VERSION or q.standard_state!='conditional_concentration_formal' or not q.waveform_reference.strip() or not 1<=len(q.pairs)<=2: raise ValueError('unsupported network convention or size')
    first=q.pairs[0]; species={}; reactions=[]; edges=[]
    common=('temperature','area','length','start','vertex','end','scan_rate','time_step','grid_points','cycles')
    for p in q.pairs:
        r=p.reaction
        if p.model_version!='cv.single_pair.1' or set(p.assumptions)!=ASSUMPTIONS or any(getattr(p,k)!=getattr(first,k) for k in common): raise ValueError('unsupported assumptions or inconsistent experiment')
        if r.kinetic_model!='concentration_bv' or r.activity_convention!='concentration_formal' or r.potential_kind!='formal' or r.reference_electrode!=q.waveform_reference or not source_ok(r.source) or not r.reaction_id.strip() or r.electrons is None: raise ValueError('unsupported reaction convention')
        if len(p.species)!=2 or r.stoichiometry is None or set(r.stoichiometry)!={s.species_id for s in p.species} or sorted(r.stoichiometry.values())!=[-1,1]: raise ValueError('only 1:1 pairs supported')
        a,b=sorted(p.species,key=lambda s:r.stoichiometry[s.species_id]); edge=(a.species_id,b.species_id)
        if any(set(edge)==set(e) for e in edges) or any(r.reaction_id==x.reaction_id for x in reactions): raise ValueError('parallel or duplicate reactions unsupported')
        for s in (a,b):
            if s.identity_state not in ('user_confirmed','registry_confirmed') or not source_ok(s.identity_source) or s.charge is None: raise ValueError('unresolved species')
            if s.species_id in species and species[s.species_id]!=s: raise ValueError('conflicting shared species record')
            species[s.species_id]=s
        edges.append(edge); reactions.append(r)
    if len({s.phase for s in species.values()})!=1: raise ValueError('one phase required')
    ids=list(species); S=np.zeros((len(ids),len(edges)))
    for j,(a,b) in enumerate(edges): S[ids.index(a),j]=-1; S[ids.index(b),j]=1
    T=value(first.temperature,'K',positive=True); A=value(first.area,'m2',positive=True); L=value(first.length,'m',positive=True)
    D=np.array([value(s.diffusivity,'m2/s',positive=True) for s in species.values()]); C=np.array([value(s.initial_concentration,'mol/m3',Basis.ENVIRONMENT,nonnegative=True) for s in species.values()])
    if sum(C)<=0: raise ValueError('empty inventory')
    ns=np.array([r.electrons for r in reactions]); beta=ns*F/(R*T); E0=np.array([value(r.potential,'V') for r in reactions]); k=np.array([value(r.rate_constant,'m/s',positive=True) for r in reactions]); alpha=np.array([value(r.transfer_coefficient,'1') for r in reactions]); z=np.array([s.charge for s in species.values()])
    if np.any((alpha<=0)|(alpha>=1)) or not np.array_equal(z@S,-ns): raise ValueError('invalid alpha or charge balance')
    start,vertex,end=[value(getattr(first,x),'V') for x in ('start','vertex','end')]; dt=value(first.time_step,'s',positive=True); rate=value(first.scan_rate,'V/s',positive=True); n=first.grid_points
    if not(start==end and start!=vertex and 2<=n<=20000 and 1<=first.cycles<=100): raise ValueError('unsupported waveform/grid')
    steps=2*first.cycles*max(2,math.ceil(abs(start-vertex)/rate/dt)); dx=L/n
    if steps>100000 or (not bounded and (steps+1)*n*len(ids)>5000000): raise ValueError('resource budget')
    trace=waveform({'cv':{'start_V':start,'vertex_V':vertex,'end_V':end,'scan_rate_V_s':rate,'cycles':first.cycles},'numerics':{'time_step_s':dt}})
    if startup_step is not None:
        if not math.isfinite(startup_step) or not 0<startup_step<=dt: raise ValueError('invalid startup step')
        stop=min(.1,float(trace[1:,0][-1]),abs(start-vertex)/rate)
        count=math.ceil(stop/startup_step)
        if count+len(trace)>100001: raise ValueError('resource budget')
        times=np.linspace(0,stop,count+1); potentials=start+(vertex-start)*times/(abs(start-vertex)/rate)
        if stop==abs(start-vertex)/rate: potentials[-1]=vertex
        trace=np.vstack((np.column_stack((times,potentials)),trace[trace[:,0]>stop]))
    if bounded and (len(trace)*(8*len(ids)+5*len(edges)+8)+32*n*len(ids)>5000000 or (len(trace)-1)*n*len(ids)>100000000): raise ValueError('bounded resource budget')
    c=np.repeat(C[:,None],n,axis=1); initial=c.sum(axis=1)*A*dx; extent=np.zeros(len(edges)); cache={}; profiles=[]; min_bulk=float(c.min()); max_condition=0.; max_boundary_residual=0.; surfaces=[]; flux=[]; inventories=[]; extents=[]; residuals=[]; corrections=[]; prev=trace[0,0]
    for t,E in trace:
        h=float(t-prev); prev=t; r=np.zeros(len(edges)); sf=c[:,0].copy(); correction=0.
        if h>0:
            if bounded and len(cache)>=8 and h not in cache: cache.clear()
            if h not in cache:
                src=np.zeros(n); src[0]=h/dx; lu=[diffusion_matrix(d,dx,h,n) for d in D]; cache[h]=(lu,np.array([l.solve(src) for l in lu]))
            lu,response=cache[h]; base=np.array([l.solve(v) for l,v in zip(lu,c)]); H=response[:,0]+dx/(2*D)
            # Row scaling avoids exponential overflow. Reject unrepresentable/ill-conditioned systems.
            u=np.log(k)-alpha*beta*(E-E0); v=np.log(k)+(1-alpha)*beta*(E-E0); m=np.maximum(0,np.maximum(u,v)); B=np.zeros((len(edges),len(ids)))
            for j,(a,b) in enumerate(edges): B[j,ids.index(a)]=np.exp(u[j]-m[j]); B[j,ids.index(b)]=-np.exp(v[j]-m[j])
            M=np.diag(np.exp(-m))-B@(H[:,None]*S); rhs=B@base[:,0]
            if not np.isfinite(M).all() or np.linalg.cond(M)>1e12: raise ValueError('ill-conditioned coupled boundary')
            # Canonical physical ordering removes permutation-dependent cancellation in the small solve.
            # Distinct charge-changing edges are ordered by their physical records, not identifiers.
            order=sorted(range(len(edges)),key=lambda j:(E0[j],ns[j],k[j],alpha[j],z[ids.index(edges[j][0])],z[ids.index(edges[j][1])],D[ids.index(edges[j][0])],D[ids.index(edges[j][1])]))
            r=np.empty(len(edges)); r[order]=np.linalg.solve(M[np.ix_(order,order)],rhs[order]); J=S@r; sf=base[:,0]+H*J
            if np.max(abs(M@r-rhs))>1e-10*max(1.,np.max(abs(rhs))): raise ValueError('boundary residual')
            sf,_,_,_=check_positivity(sf,sum(C)); c,_,_,correction=check_positivity(base+response*J[:,None],sum(C)); extent+=A*h*r
        inv=c.sum(axis=1)*A*dx; err=inv-initial-S@extent
        if np.max(abs(err))>1e-7*sum(initial): raise ValueError('inventory balance')
        if not bounded: profiles.append(c.copy())
        min_bulk=min(min_bulk,float(c.min()))
        if h>0:
            max_condition=max(max_condition,float(np.linalg.cond(M))); max_boundary_residual=max(max_boundary_residual,float(np.max(abs(M@r-rhs))/max(1.,np.max(abs(rhs)))))
        surfaces.append(sf); flux.append(r); inventories.append(inv); extents.append(extent.copy()); residuals.append(err); corrections.append(correction*A*dx)
    flux=np.array(flux); inv=np.array(inventories); ext=np.array(extents); currents=-F*A*flux*ns; total=currents.sum(axis=1); charge=np.r_[0.,np.cumsum(total[1:]*np.diff(trace[:,0]))]; ionic=F*((inv-initial)@z)
    if not np.isfinite(charge).all() or np.max(abs(charge-ionic))>1e-7*F*sum(initial)*max(ns): raise ValueError('charge balance')
    result=dict(model_version=VERSION,validation_level='NOT_VALIDATED',configuration_json=q.to_json(),species_ids=ids,reaction_ids=[r.reaction_id for r in reactions],stoichiometry=S,time_s=trace[:,0],potential_V=trace[:,1],x_m=(np.arange(n)+.5)*dx,current_A=total,reaction_current_A=currents,reaction_flux_mol_m2_s=flux,species_flux_mol_m2_s=flux@S.T,profiles_mol_m3=np.array(profiles),surface_mol_m3=np.array(surfaces),inventory_mol=inv,reaction_extent_mol=ext,reaction_charge_C=-F*ext*ns,faradaic_charge_C=charge,ionic_charge_change_C=ionic,balance_residual_mol=np.array(residuals),roundoff_added_mol=np.array(corrections))

    if bounded:
        result.pop("profiles_mol_m3")
        result.update(final_profile_mol_m3=c.copy(),min_bulk_mol_m3=min_bulk,max_condition=max_condition,max_boundary_residual=max_boundary_residual,startup_step_s=startup_step)
    return result
