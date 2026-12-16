"""Exact-snapshot physical evidence intake; no production approvals shipped."""
from dataclasses import dataclass
from .model_qualification import qualify
from ..presolver.qualification import digest, sourced
from ..presolver.stokes_einstein import REQUIRED, DiffusivityRequest
from ..domain.schemas import Source

@dataclass(frozen=True, slots=True)
class PhysicalQualification:
    status: str
    reason: str
    evidence_sha256: str | None = None
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    execution_authorized: bool = False


def assess(raw, species_id, request, *, expected_sha256, formulation, evidence, assumed_consent=False):
    """Require separate sourced evidence for every assumption; declarations are not approvals."""
    def no(reason): return PhysicalQualification('BLOCKED', reason)
    try:
        if type(request) is not DiffusivityRequest: return no('unsupported request')
        r = DiffusivityRequest.from_json(request.to_json())
        q = qualify(raw, species_id, r, expected_sha256=expected_sha256, formulation=formulation, assumed_consent=assumed_consent)
        if q.status != 'CONDITIONAL_MATH_QUALIFIED': return no(q.reason)
        if type(evidence) is not dict or set(evidence) != REQUIRED: return no('exact physical evidence coverage required')
        conditions = dict(configuration_sha256=expected_sha256, request_sha256=digest(r.to_dict()), formulation=formulation, phase=r.phase, chemical_id=species_id)
        records = {}
        for assumption in sorted(REQUIRED):
            s = Source.from_dict(evidence[assumption])
            if not sourced(s) or any(s.conditions.get(k)!=v for k,v in conditions.items()): return no('incompatible evidence: '+assumption)
            if s.conditions.get('assumption') != assumption or s.conditions.get('finding') != 'supported': return no('unsupported assumption: '+assumption)
            records[assumption] = s.to_dict()
        return PhysicalQualification('EVIDENCE_REVIEW_REQUIRED', 'Declarations matched; no independently approved physical evidence registry shipped', digest(records))
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError):
        return no('invalid physical evidence')
