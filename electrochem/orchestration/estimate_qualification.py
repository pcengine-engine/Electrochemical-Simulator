"""Prequalification of one existing estimator; never promotes screening proxies."""
from dataclasses import dataclass
from .binding import bind_diffusivity
from .interpretation import interpret, parse
from ..domain.schemas import ParameterRecord, Evidence, Applicability
from ..presolver.stokes_einstein import DiffusivityRequest

@dataclass(frozen=True, slots=True)
class EstimateQualification:
    status: str
    reason: str
    configuration_sha256: str | None = None
    screening: object = None
    execution_authorized: bool = False
    predictive_authorized: bool = False
    experimental_validity: str = 'NOT_VALIDATED'
    model_discrepancy: str = 'UNKNOWN'


def prequalify_diffusivity(raw, species_id, request, *, expected_sha256,
                           formulation, assumed_consent=False):
    """Check declared dependency conditions and exact target; retain proxy status."""
    def blocked(reason):
        return EstimateQualification('BLOCKED', reason)
    try:
        result = interpret(raw)
        if not result.proposal or result.configuration_sha256 != expected_sha256:
            return blocked('invalid or stale configuration')
        if type(formulation) is not str or not formulation.strip():
            return blocked('missing formulation')
        if type(request) is not DiffusivityRequest:
            return blocked('unsupported request')
        r = DiffusivityRequest.from_json(request.to_json())
        bound = bind_diffusivity(raw, species_id, r)
        config = parse(result.normalized_request_json, 'json')
        temperature = ParameterRecord.from_dict(config['temperature']).quantity.si_value
        conditions = dict(formulation=formulation, phase=bound.phase, temperature_K=temperature)
        for p in r.inputs.parameters:
            if (p.origin != 'supplied' or p.dependencies or p.dependency_roles or
                p.usage != 'computational' or p.evidence not in
                (Evidence.MEASURED, Evidence.LITERATURE, Evidence.ASSUMED) or
                p.applicability not in (Applicability.TARGET, Applicability.MATCHED)):
                return blocked('unqualified dependency: '+p.name)
            if p.evidence == Evidence.ASSUMED and assumed_consent is not True:
                return blocked('assumption consent required')
            if not p.source or any(p.source.conditions.get(k)!=v for k,v in conditions.items()):
                return blocked('dependency conditions mismatch: '+p.name)
        if bound.screening.status != 'PROXY_ONLY':
            return blocked('estimator refused')
        candidate = ParameterRecord.from_json(bound.screening.result_json)
        target = ParameterRecord.from_dict(next(s for s in config['species'] if s['species_id']==species_id)['diffusivity'])
        if target.quantity.si_value != candidate.quantity.si_value:
            return blocked('target differs from recomputed estimate')
        return EstimateQualification('PREQUALIFIED_PROXY_ONLY', 'model authorization outstanding', result.configuration_sha256, bound)
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError, StopIteration):
        return blocked('invalid qualification input')
