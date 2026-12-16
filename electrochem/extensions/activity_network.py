"""Explicit constant-gamma network; algebraic reduction, never a fallback."""
from dataclasses import dataclass
import math
import numpy as np
from ..domain.schemas import Record, ParameterRecord, Basis, Quantity, Evidence, Source, Applicability
from ..general_cv import CVRequest, ASSUMPTIONS, value
from ..activity_cv import REQUIRED, nernst
from ..model import F,R
from .network_cv import NetworkRequest, run_network, VERSION as FORMAL
VERSION='cv.shared_species.activity.1'
@dataclass(kw_only=True)
class ActivityNetworkRequest(Record):
    model_version: str
    pairs: list[CVRequest]
    standard_state: str
    standard_concentration: ParameterRecord
    quotient: str
    waveform_reference: str
    activity_coefficients: dict[str,ParameterRecord]

def derived(name,x,unit):
    return ParameterRecord(name=name,quantity=Quantity(value=x,units=unit,basis=Basis.NONE),evidence=Evidence.CALCULATED,applicability=Applicability.TARGET,source=Source(source_id=VERSION,locator='constant gamma algebraic transformation',method='exact substitution',version='1'))

def effective_request(request):
    q=ActivityNetworkRequest.from_json(request.to_json())
    if q.model_version!=VERSION or q.standard_state!='concentration' or q.quotient!='product_over_reactant' or not 1<=len(q.pairs)<=2: raise ValueError('unsupported activity network convention')
    if value(q.standard_concentration,'mol/m3',Basis.ENVIRONMENT,positive=True)!=1000.: raise ValueError('unsupported standard concentration')
    ids={s.species_id for p in q.pairs for s in p.species}
    if set(q.activity_coefficients)!=ids: raise ValueError('missing or extra activity coefficients')
    gamma={i:value(v,'1',positive=True) for i,v in q.activity_coefficients.items()}
    pairs=[]
    for p in q.pairs:
        r=p.reaction
        if p.model_version!=VERSION or set(p.assumptions)!=REQUIRED or r.potential_kind!='standard' or r.kinetic_model!='activity_bv' or r.activity_convention!='constant_gamma_concentration_standard' or r.reference_electrode!=q.waveform_reference: raise ValueError('unsupported reaction convention')
        if len(p.species)!=2 or r.stoichiometry is None or set(r.stoichiometry)!={s.species_id for s in p.species} or sorted(r.stoichiometry.values())!=[-1,1] or r.electrons is None: raise ValueError('unsupported stoichiometry')
        a,b=sorted(p.species,key=lambda s:r.stoichiometry[s.species_id]); ga,gb=gamma[a.species_id],gamma[b.species_id]
        beta=r.electrons*F/(R*value(p.temperature,'K',positive=True)); alpha=value(r.transfer_coefficient,'1'); k=value(r.rate_constant,'m/s',positive=True); E=value(r.potential,'V')
        if not 0<alpha<1 or not math.isfinite(beta) or beta<=0: raise ValueError('invalid thermal or kinetic parameter')
        if (ga,gb)!=(1.,1.):
            try: ke=math.exp(math.log(k)+(1-alpha)*math.log(ga)+alpha*math.log(gb)); ee=E+(math.log(ga)-math.log(gb))/beta
            except OverflowError as exc: raise ValueError('unrepresentable effective kinetics') from exc
            if not math.isfinite(ke) or ke<=0 or not math.isfinite(ee): raise ValueError('unrepresentable effective kinetics')
            r.rate_constant=derived('effective rate',ke,'m/s'); r.potential=derived('effective potential',ee,'V')
        r.potential_kind='formal'; r.kinetic_model='concentration_bv'; r.activity_convention='concentration_formal'; p.model_version='cv.single_pair.1'; p.assumptions=sorted(ASSUMPTIONS); pairs.append(p)
    return NetworkRequest(model_version=FORMAL,pairs=pairs,standard_state='conditional_concentration_formal',waveform_reference=q.waveform_reference)

def run_activity_network(request, *, bounded=False, startup_step=None):
    q=ActivityNetworkRequest.from_json(request.to_json()); effective=effective_request(q)
    o=run_network(effective,bounded=bounded,startup_step=startup_step)
    gamma=np.array([value(q.activity_coefficients[i],'1',positive=True) for i in o['species_ids']]); a=o['surface_mol_m3']*gamma/1000.
    if not np.isfinite(a).all(): raise ValueError('unrepresentable activities')
    eq=[]
    for row in a:
        vals=[]
        for p in q.pairs:
            r=p.reaction; x,y=sorted(r.stoichiometry,key=r.stoichiometry.get); ax,ay=row[o['species_ids'].index(x)],row[o['species_ids'].index(y)]
            vals.append(nernst(value(r.potential,'V'),r.electrons*F/(R*value(p.temperature,'K')),ax,ay) if min(ax,ay)>0 else None)
        eq.append(vals)
    o.update(model_version=VERSION,configuration_json=q.to_json(),effective_configuration_json=effective.to_json(),surface_activities=a,equilibrium_potential_V=eq,solver_execution='COMPLETED',numerical_screening='NOT_ESTABLISHED',overall_readiness='EXPLORATORY_ONLY',physical_applicability='NOT_ASSESSED',experimental_validity='NOT_VALIDATED')
    return o
