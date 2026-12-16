"""Stage 7A: route proposal only; no solver calls or parameter inference."""
from dataclasses import dataclass
from hashlib import sha256
from ..general_cv import CVRequest, ASSUMPTIONS, VERSION as FORMAL
from ..activity_cv import ActivityCVRequest, REQUIRED, VERSION as ACTIVITY

@dataclass(frozen=True, slots=True)
class RouteProposal:
    route: str | None
    configuration_json: str | None
    configuration_sha256: str | None
    status: str
    reasons: tuple[str, ...]
    @property
    def predictive_authorized(self): return False
    @property
    def experimental_validity(self): return 'NOT_VALIDATED'
    @property
    def solver_execution(self): return 'NOT_STARTED'
    @property
    def numerical_screening(self): return 'NOT_ESTABLISHED'

def propose(request):
    """Return a bounded proposal, never permission to execute or predict."""
    def reject(reason): return RouteProposal(None,None,None,'BLOCKED',(reason,))
    if type(request) not in (CVRequest, ActivityCVRequest): return reject('unsupported request type')
    try:
        raw=request.to_json(); q=type(request).from_json(raw)
        activity=type(q) is ActivityCVRequest
        route=ACTIVITY if activity else FORMAL
        if q.model_version!=route: return reject('route/type mismatch')
        if set(q.assumptions)!=(REQUIRED if activity else ASSUMPTIONS): return reject('unsupported or missing assumptions')
        r=q.reaction
        expected=('standard','constant_gamma_concentration_standard','activity_bv') if activity else ('formal','concentration_formal','concentration_bv')
        if (r.potential_kind,r.activity_convention,r.kinetic_model)!=expected: return reject('incompatible reaction convention')
        if len(q.species)!=2 or len({s.phase for s in q.species})!=1 or r.stoichiometry is None or set(r.stoichiometry)!={s.species_id for s in q.species} or sorted(r.stoichiometry.values())!=[-1,1]: return reject('unsupported phase or stoichiometry')
        if activity and (q.standard_state!='concentration' or q.quotient!='product_over_reactant' or q.waveform_reference!=r.reference_electrode or set(q.activity_coefficients)!={s.species_id for s in q.species}): return reject('incompatible activity contract')
        return RouteProposal(route,raw,sha256(raw.encode()).hexdigest(),'PROPOSED_ONLY',('parameter validation and readiness checks required',))
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError): return reject('invalid request snapshot')
