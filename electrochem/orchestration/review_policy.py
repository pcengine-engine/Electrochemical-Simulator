"""D3 review binding. Private test harness is not a production approval source."""
from dataclasses import dataclass
from .physical_qualification import assess
from .model_qualification import qualify
from .authorization import authorize
from ..presolver.qualification import digest

POLICY = 'stokes-einstein.review-bound.v1'
# No independently reviewed physical records have been supplied.
_APPROVED = frozenset()

@dataclass(frozen=True, slots=True)
class ReviewDecision:
    status: str
    reason: str
    review_sha256: str | None = None
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    solver_execution: str = 'NOT_STARTED'
    execution_authorized: bool = False


def _review(raw, species_id, request, *, expected_sha256, formulation, evidence,
            exploratory_consent, assumed_consent, approved):
    def no(reason): return ReviewDecision('BLOCKED', reason)
    try:
        if exploratory_consent is not True: return no('exploratory consent required')
        p = assess(raw, species_id, request, expected_sha256=expected_sha256,
                   formulation=formulation, evidence=evidence, assumed_consent=assumed_consent)
        if p.status != 'EVIDENCE_REVIEW_REQUIRED': return no(p.reason)
        q = qualify(raw, species_id, request, expected_sha256=expected_sha256,
                    formulation=formulation, assumed_consent=assumed_consent)
        if q.status != 'CONDITIONAL_MATH_QUALIFIED': return no(q.reason)
        key = digest(dict(policy=POLICY, configuration=expected_sha256, species=species_id,
                          request=request.to_dict(), evidence=p.evidence_sha256,
                          dependencies=q.dependency_hashes, interval=q.input_interval))
        if key not in approved:
            return ReviewDecision('REVIEW_REQUIRED','No independently approved exact review record',key)
        # This is a review decision only. Never bypass the existing input gate.
        a = authorize(raw, expected_sha256=expected_sha256, formulation=formulation,
                      exploratory_consent=True, assumed_consent=assumed_consent)
        if a.status != 'EXPLORATORY_READY':
            return ReviewDecision('BLOCKED_INPUT_AUTHORIZATION','Other input authorization not established',key)
        return ReviewDecision('REVIEW_MATCHED','Exact review matched; estimated solver assignment remains disabled',key)
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError):
        return no('invalid review input')


def review(raw, species_id, request, *, expected_sha256, formulation, evidence,
           exploratory_consent=False, assumed_consent=False):
    return _review(raw, species_id, request, expected_sha256=expected_sha256,
                   formulation=formulation, evidence=evidence, exploratory_consent=exploratory_consent,
                   assumed_consent=assumed_consent, approved=_APPROVED)
