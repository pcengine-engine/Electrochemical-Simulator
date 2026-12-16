"""Versioned homogeneous two-species CV; no automatic property resolution."""
from dataclasses import dataclass
import math
import numpy as np
from .domain.schemas import Record, Source, ParameterRecord, Basis, Applicability, Evidence
from .model import F, R, waveform, diffusion_matrix
from .numerical import face_kinetics, check_positivity

VERSION = 'cv.single_pair.1'

@dataclass(kw_only=True)
class Species(Record):
    species_id: str
    phase: str
    identity_state: str
    identity_source: Source | None
    charge: int | None
    atoms: dict[str,int] | None
    diffusivity: ParameterRecord
    initial_concentration: ParameterRecord
    def __post_init__(self):
        super().__post_init__()
        if not self.species_id.strip() or not self.phase.strip(): raise ValueError('missing species or phase')
        if self.identity_state not in ('unknown','user_entered','user_confirmed','registry_confirmed'): raise ValueError('invalid identity state')
        if self.atoms is not None and (not self.atoms or any(not k.strip() or v<=0 for k,v in self.atoms.items())): raise ValueError('invalid elemental composition')

@dataclass(kw_only=True)
class ReactionSpec(Record):
    reaction_id: str
    stoichiometry: dict[str,int] | None
    electrons: int | None
    source: Source | None
    potential: ParameterRecord
    potential_kind: str
    reference_electrode: str
    activity_convention: str
    kinetic_model: str
    rate_constant: ParameterRecord
    transfer_coefficient: ParameterRecord
    def __post_init__(self):
        super().__post_init__()
        if self.electrons is not None and self.electrons<1: raise ValueError('invalid electron count')
        if self.stoichiometry is not None and (not self.stoichiometry or any(v==0 for v in self.stoichiometry.values())): raise ValueError('invalid stoichiometry')
        if self.potential_kind not in ('formal','standard','unknown'): raise ValueError('invalid potential kind')

@dataclass(kw_only=True)
class CVRequest(Record):
    model_version: str
    species: list[Species]
    reaction: ReactionSpec
    temperature: ParameterRecord
    area: ParameterRecord
    length: ParameterRecord
    start: ParameterRecord
    vertex: ParameterRecord
    end: ParameterRecord
    scan_rate: ParameterRecord
    time_step: ParameterRecord
    grid_points: int
    cycles: int
    assumptions: list[str]
    def __post_init__(self):
        super().__post_init__()
        ids=[s.species_id for s in self.species]
        if len(set(ids))!=len(ids): raise ValueError('duplicate species')
        r=self.reaction
        if r.stoichiometry is not None:
            if not set(r.stoichiometry)<=set(ids): raise ValueError('unknown stoichiometric species')
            terms=[(s,r.stoichiometry[s.species_id]) for s in self.species if s.species_id in r.stoichiometry]
            if r.electrons is not None and all(s.charge is not None for s,v in terms) and sum(s.charge*v for s,v in terms)!=-r.electrons: raise ValueError('charge imbalance')
            if all(s.atoms is not None for s,v in terms):
                for a in {a for s,v in terms for a in s.atoms}:
                    if sum(s.atoms.get(a,0)*v for s,v in terms): raise ValueError('element imbalance')

ASSUMPTIONS={'homogeneous_liquid','planar_1d','supporting_electrolyte_no_migration','constant_diffusivity','concentration_formal_potential','no_side_reactions','zero_resistance_and_capacitance','closed_outer_boundary'}

def source_ok(s):
    return s is not None and all(x.strip() for x in (s.source_id,s.locator,s.method,s.version))

def value(p,unit,basis=Basis.NONE,positive=False,nonnegative=False):
    if p.quantity is None or p.evidence==Evidence.UNRESOLVED or not p.active or p.conflicts or not source_ok(p.source) or p.applicability not in (Applicability.TARGET,Applicability.MATCHED): raise ValueError('unresolved or inapplicable parameter: '+p.name)
    q=p.quantity
    if q.si_units!=unit or q.basis!=basis: raise ValueError('wrong units or basis: '+p.name)
    x=q.si_value
    if (positive and x<=0) or (nonnegative and x<0): raise ValueError('nonphysical parameter: '+p.name)
    return x

def run_general_cv(request: CVRequest):
    """Explicit opt-in; invalid/unsupported requests raise ValueError, never fall back."""
    q=CVRequest.from_json(request.to_json()); r=q.reaction
    if q.model_version!=VERSION: raise ValueError('unsupported model version')
    if not ASSUMPTIONS<=set(q.assumptions): raise ValueError('missing model assumptions')
    if r.kinetic_model!='concentration_bv' or r.activity_convention!='concentration_formal' or r.potential_kind!='formal': raise ValueError('unsupported kinetics/activity/potential convention')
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
    trace=waveform({'cv':{'start_V':start,'vertex_V':vertex,'end_V':end,'scan_rate_V_s':rate,'cycles':q.cycles},'numerics':{'time_step_s':dt}})
    c=np.array([np.full(n,x) for x in C]); initial=c.sum(axis=1)*A*dx; extent=0.; cache={}; profiles=[]; surface=[]; fluxes=[]; inventories=[]; errors=[]; corrections=[]; prev=trace[0,0]
    for t,E in trace:
        h=float(t-prev); prev=t; flux=0.; sf=c[:,0].copy(); added=0.
        if h>0:
            if h not in cache:
                src=np.zeros(n); src[0]=h/dx
                lu=[diffusion_matrix(d,dx,h,n) for d in D]; cache[h]=(lu,[l.solve(src) for l in lu])
            lu,response=cache[h]; base=[l.solve(v) for l,v in zip(lu,c)]
            flux,ca,cb,_=face_kinetics(base[0][0],base[1][0],response[0][0]+dx/(2*D[0]),response[1][0]+dx/(2*D[1]),k,1.,alpha,beta,E-E0)
            sf=np.array([ca,cb]); extent+=flux*A*h
            for i,sign in enumerate((-1,1)):
                c[i],_,_,correction=check_positivity(base[i]+sign*response[i]*flux,sum(C)); added+=correction*A*dx
        inv=c.sum(axis=1)*A*dx; error=inv-initial-np.array([-extent,extent]); errors.append(error); corrections.append(added)
        if not np.isfinite(sf).all() or min(sf)<0 or max(abs(error))>1e-7*sum(initial): raise ValueError('numerical balance or positivity failure')
        profiles.append(c.copy()); surface.append(sf); fluxes.append(flux); inventories.append(inv)
    fluxes=np.array(fluxes)
    return {'model_version':VERSION,'validation_level':'NOT_VALIDATED','configuration_json':q.to_json(),'species_ids':[a.species_id,b.species_id],'time_s':trace[:,0],'potential_V':trace[:,1],'current_A':-r.electrons*F*A*fluxes,'reaction_flux_mol_m2_s':fluxes,'surface_mol_m3':np.array(surface),'profiles_mol_m3':np.array(profiles),'inventory_mol':np.array(inventories),'balance_residual_mol':np.array(errors),'roundoff_added_mol':np.array(corrections),'x_m':(np.arange(n)+.5)*dx}
