"""Fail-closed bridge between estimator prequalification and execution readiness."""
from dataclasses import dataclass
from .authorization import authorize, Authorization
from .estimate_qualification import prequalify_diffusivity
from .interpretation import interpret

@dataclass(frozen=True, slots=True)
class EstimateAuthorization:
    status: str
    reason: str
    configuration_sha256: str | None = None
    prequalification_status: str = 'NOT_RUN'
    explicit_authorization: Authorization | None = None
    estimated_execution_authorized: bool = False
    predictive_authorized: bool = False
    experimental_validity: str = 'NOT_VALIDATED'
    solver_execution: str = 'NOT_STARTED'


def authorize_estimate(raw, species_id, request, *, expected_sha256,
                       formulation, exploratory_consent=False, assumed_consent=False):
    """Never treat a screening result or a caller assertion as model approval."""
    try:
        result = interpret(raw)
        digest = result.configuration_sha256
        if not result.proposal or result.errors or result.missing or result.unresolved:
            return EstimateAuthorization('BLOCKED', 'invalid scientific configuration', digest)
        if exploratory_consent is not True or digest != expected_sha256:
            return EstimateAuthorization('BLOCKED', 'consent and exact configuration required', digest)
        q = prequalify_diffusivity(raw, species_id, request, expected_sha256=digest,
                                  formulation=formulation, assumed_consent=assumed_consent)
        if q.status != 'PREQUALIFIED_PROXY_ONLY':
            return EstimateAuthorization('BLOCKED', q.reason, digest, q.status)
        explicit = authorize(raw, expected_sha256=digest, formulation=formulation,
                             exploratory_consent=True, assumed_consent=assumed_consent)
        # Existing explicit authorization cannot authorize the estimated route,
        # even when a caller labels the same numeric value as supplied.
        return EstimateAuthorization('BLOCKED_MODEL_QUALIFICATION',
            'Stokes–Einstein provider is screening-only; no approved execution qualification shipped',
            digest, q.status, explicit)
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError):
        return EstimateAuthorization('BLOCKED', 'invalid estimate authorization input')
