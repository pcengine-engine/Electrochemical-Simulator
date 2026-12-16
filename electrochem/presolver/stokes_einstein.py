"""Offline phase-specific screening; never assigns solver inputs."""
from dataclasses import dataclass, field
from pathlib import Path
import hashlib, math
from ..domain.schemas import Record, ParameterRecord, ParameterBundle, Quantity, Source, Evidence, Applicability, Basis, Uncertainty
from .qualification import Identity, sourced

KB = 1.380649e-23  # exact SI Boltzmann constant
REQUIRED = {'homogeneous_newtonian_liquid','dilute_tracer','continuum_hydrodynamics','spherical_no_slip_effective_radius','thermal_equilibrium'}

@dataclass(kw_only=True)
class DiffusivityRequest(Record):
    phase: str
    domain: str
    identity: Identity|None = None
    inputs: ParameterBundle
    assumptions: list[str] = field(default_factory=list)
    interval_justification: Source|None = None

# No approved structured-liquid validation records are shipped. Caller assertions cannot override this.
def screen(request: DiffusivityRequest) -> ParameterRecord:
    r=DiffusivityRequest.from_json(request.to_json())
    source=Source(source_id='stokes_einstein_screening',locator='electrochem/presolver/stokes_einstein.py',method='D=k_B*T/(6*pi*eta*r_h)',version=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),conditions={'request':r.to_dict(),'k_B_J_K':KB})
    common=dict(name=f'{r.phase}/diffusivity',source=source,assumptions=r.assumptions,chemical_id=r.identity.chemical_id if r.identity else None)
    def refuse(reason):
        return ParameterRecord(**common,quantity=None,evidence=Evidence.UNRESOLVED,limitations=[reason])
    if r.domain!='homogeneous_liquid':return refuse('outside homogeneous-liquid domain; no approved applicable validation record')
    if not r.phase.strip() or not r.identity or not r.identity.chemical_id.strip() or not sourced(r.identity.source):return refuse('explicit phase and sourced chemical identity state required')
    if r.identity.state=='user_entered':return refuse('user-entered identity alone is insufficient for screening')
    if not REQUIRED.issubset(r.assumptions):return refuse('required applicability assumptions missing')
    by={p.name:p for p in r.inputs.parameters}; vals=[]; bounds=[]; used=[]
    try:
        for name,unit in [('temperature','K'),('viscosity','Pa s'),('hydrodynamic_radius','m')]:
            p=by.get(name)
            if not p or not p.active or p.conflicts or not p.quantity or not sourced(p.source) or p.applicability not in (Applicability.TARGET,Applicability.MATCHED):raise ValueError('missing or inapplicable '+name)
            q=p.quantity
            if q.si_units!=unit or q.basis!=Basis.NONE or q.si_value<=0:raise ValueError('invalid units, basis or value: '+name)
            if p.source.conditions.get('phase')!=r.phase:raise ValueError('phase mismatch: '+name)
            if name=='hydrodynamic_radius' and p.chemical_id!=r.identity.chemical_id:raise ValueError('radius identity mismatch')
            b=p.normalized_uncertainty()
            if b and (not all(math.isfinite(x) and x>0 for x in b.values())):raise ValueError('nonphysical interval: '+name)
            vals.append(q.si_value); bounds.append(b); used.append(name)
        def calc(t,e,a):
            d=KB*t/(6*math.pi*e*a)
            if not math.isfinite(d) or d<=0:raise ValueError('nonrepresentable diffusivity')
            return d
        d=calc(*vals); uncertainty=Uncertainty()
        if all(bounds) and sourced(r.interval_justification) and r.interval_justification.conditions.get('kind')=='joint_input_bounds':
            t,e,a=bounds
            uncertainty=Uncertainty(kind='interval',lower=calc(t['lower'],e['upper'],a['upper']),upper=calc(t['upper'],e['lower'],a['lower']))
        return ParameterRecord(**common,quantity=Quantity(value=d,units='m2/s',basis=Basis.NONE),evidence=Evidence.ESTIMATED,applicability=Applicability.PROXY,uncertainty=uncertainty,dependencies=used,physical_rule='positive',expected_unit='m2/s',applicability_reason='conditional homogeneous-liquid screening only',limitations=['Not validated or authorized for solver use','Identity state is a declaration, not registry authentication','Intervals, if present, bound input variation only; model discrepancy excluded'])
    except (ValueError,ArithmeticError) as exc:return refuse(str(exc))
