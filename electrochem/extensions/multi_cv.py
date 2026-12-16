"""Independent redox couples at one prescribed potential; no coupled kinetics."""
from dataclasses import dataclass
import numpy as np
from ..domain.schemas import Record
from ..general_cv import CVRequest, run_general_cv, VERSION as FORMAL, value
from ..activity_cv import ActivityCVRequest, run_activity_cv, VERSION as ACTIVITY
from ..model import F

VERSION = 'cv.independent_couples.1'
COMMON = ('temperature','area','length','start','vertex','end','scan_rate','time_step','grid_points','cycles')

@dataclass(kw_only=True)
class Couple(Record):
    request: ActivityCVRequest | CVRequest
    standard_state: str
    waveform_reference: str

@dataclass(kw_only=True)
class MultiCVRequest(Record):
    model_version: str
    couples: list[Couple]
    assumptions: list[str]


def run_multi_cv(request: MultiCVRequest):
    q = MultiCVRequest.from_json(request.to_json())
    if q.model_version != VERSION: raise ValueError('unsupported multi-couple model version')
    if set(q.assumptions) != {'independent_couples','no_shared_species','no_side_reactions','prescribed_common_potential','constant_independent_properties'}:
        raise ValueError('unsupported or missing independence assumptions')
    if not 1 <= len(q.couples) <= 8: raise ValueError('supported couple count is 1–8')
    first=q.couples[0]; ids=set(); reactions=set(); phases=set(); runs=[]
    for pair in q.couples:
        r=pair.request; rid=r.reaction.reaction_id
        if rid in reactions: raise ValueError('duplicate reaction identifier')
        reactions.add(rid)
        names={s.species_id for s in r.species}
        if ids & names: raise ValueError('shared species networks unsupported')
        ids.update(names); phases.update(s.phase for s in r.species)
        if len(phases)!=1: raise ValueError('only one homogeneous phase supported')
        if any(getattr(r,k)!=getattr(first.request,k) for k in COMMON): raise ValueError('common experiment inputs must match exactly')
        if not pair.waveform_reference.strip() or pair.waveform_reference!=first.waveform_reference or pair.waveform_reference!=r.reaction.reference_electrode: raise ValueError('inconsistent potential reference')
        if r.model_version==ACTIVITY and isinstance(r,ActivityCVRequest):
            if pair.standard_state!='concentration' or pair.waveform_reference!=r.waveform_reference: raise ValueError('inconsistent activity standard state or reference')
            fn=run_activity_cv
        elif r.model_version==FORMAL and type(r) is CVRequest:
            if pair.standard_state!='conditional_concentration_formal': raise ValueError('formal potential requires conditional concentration convention')
            fn=run_general_cv
        else: raise ValueError('unsupported couple model')
        runs.append((rid,r,fn))
    # Bound aggregate profile storage before solving (same waveform for every couple).
    import math
    r=first.request
    steps=2*r.cycles*max(2,math.ceil(abs(value(r.start,'V')-value(r.vertex,'V'))/value(r.scan_rate,'V/s',positive=True)/value(r.time_step,'s',positive=True)))+1
    if r.grid_points*steps*len(runs)>5000000: raise ValueError('aggregate profile budget exceeded')
    results={}; currents=[]; charges=[]; ionic=[]; scale=0.
    for rid,r,fn in runs:
        o=fn(r); t=o['time_s']; I=o['current_A']; A=value(r.area,'m2',positive=True)
        flux=o['reaction_flux_mol_m2_s']; inv=o['inventory_mol']; z=np.array([next(s.charge for s in r.species if s.species_id==i) for i in o['species_ids']])
        extent=np.r_[0.,np.cumsum(A*flux[1:]*np.diff(t))]
        charge=np.r_[0.,np.cumsum(I[1:]*np.diff(t))]
        delta=inv-inv[0]; ion=F*(delta@z); bound=F*r.reaction.electrons*sum(inv[0]); scale+=bound
        if not all(np.isfinite(x).all() for x in (I,flux,inv,extent,charge,ion)) or np.max(abs(charge+F*r.reaction.electrons*extent))>1e-7*bound or np.max(abs(ion-charge))>1e-7*bound: raise ValueError('reaction charge balance failure')
        o.update(species_flux_mol_m2_s=flux[:,None]*np.array([-1.,1.]),reaction_extent_mol=extent,faradaic_charge_C=charge,ionic_charge_change_C=ion)
        if results:
            ref=next(iter(results.values()))
            for key in ('time_s','potential_V','x_m'):
                if not np.array_equal(ref[key],o[key]): raise ValueError('inconsistent numerical grids')
        results[rid]=o; currents.append(I); charges.append(charge); ionic.append(ion)
    ref=next(iter(results.values())); total=np.sum(currents,axis=0); Q=np.r_[0.,np.cumsum(total[1:]*np.diff(ref['time_s']))]; ion=np.sum(ionic,axis=0)
    if not np.isfinite(Q).all() or max(abs(Q-np.sum(charges,axis=0)))>1e-7*scale or max(abs(Q-ion))>1e-7*scale: raise ValueError('total charge balance failure')
    return dict(model_version=VERSION,validation_level='NOT_VALIDATED',configuration_json=q.to_json(),time_s=ref['time_s'],potential_V=ref['potential_V'],x_m=ref['x_m'],current_A=total,faradaic_charge_C=Q,ionic_charge_change_C=ion,reactions=results)
