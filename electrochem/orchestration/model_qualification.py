"""Conditional mathematical qualification; no promotion or solver dispatch."""
from dataclasses import dataclass
from decimal import Decimal, localcontext
from .estimate_qualification import prequalify_diffusivity
from ..presolver.stokes_einstein import DiffusivityRequest, REQUIRED
from ..domain.schemas import ParameterRecord

POLICY = 'stokes-einstein.conditional-math.v1'

@dataclass(frozen=True, slots=True)
class ModelQualification:
    status: str
    reason: str
    policy: str = POLICY
    configuration_sha256: str | None = None
    dependency_hashes: tuple = ()
    nominal: float | None = None
    input_interval: tuple | None = None
    model_discrepancy: str = 'UNKNOWN'
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    execution_authorized: bool = False


def reference(t, eta, radius):
    with localcontext() as ctx:
        ctx.prec = 50
        t, eta, radius = map(lambda x: Decimal(str(x)), (t, eta, radius))
        return float(Decimal('1.380649e-23') * t / (6 * Decimal('3.1415926535897932384626433832795028841971693993751') * eta * radius))


def qualify(raw, species_id, request, *, expected_sha256, formulation, assumed_consent=False):
    import math
    def blocked(reason): return ModelQualification('BLOCKED', reason)
    try:
        if type(request) is not DiffusivityRequest: return blocked('unsupported request')
        r = DiffusivityRequest.from_json(request.to_json())
        q = prequalify_diffusivity(raw, species_id, r, expected_sha256=expected_sha256, formulation=formulation, assumed_consent=assumed_consent)
        if q.status != 'PREQUALIFIED_PROXY_ONLY': return blocked(q.reason)
        if assumed_consent is not True or set(r.assumptions) != REQUIRED:
            return blocked('exact supported physical assumptions and consent required')
        by = {p.name:p for p in r.inputs.parameters}
        ps = [by[n] for n in ('temperature','viscosity','hydrodynamic_radius')]
        bounds = [p.normalized_uncertainty() for p in ps]
        if not all(bounds): return blocked('explicit joint input intervals required')
        candidate = ParameterRecord.from_json(q.screening.screening.result_json)
        if candidate.uncertainty.kind != 'interval': return blocked('joint interval justification required')
        t,e,a = bounds
        nominal = reference(*(p.quantity.si_value for p in ps))
        lo = reference(t['lower'],e['upper'],a['upper'])
        hi = reference(t['upper'],e['lower'],a['lower'])
        if not all(math.isfinite(x) and x>0 for x in (nominal,lo,hi)) or not lo<=nominal<=hi:
            return blocked('invalid reference interval')
        # New comparison tolerance only; no existing solver threshold changed.
        if not all(math.isclose(x,y,rel_tol=1e-12,abs_tol=0) for x,y in zip((nominal,lo,hi),(candidate.quantity.si_value,candidate.uncertainty.lower,candidate.uncertainty.upper))):
            return blocked('independent arithmetic disagreement')
        return ModelQualification('CONDITIONAL_MATH_QUALIFIED','Declared domain only; physical applicability and execution approval outstanding',configuration_sha256=q.configuration_sha256,dependency_hashes=q.screening.dependency_hashes,nominal=nominal,input_interval=(lo,hi))
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError):
        return blocked('invalid qualification input')
