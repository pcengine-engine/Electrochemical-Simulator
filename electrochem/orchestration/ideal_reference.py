"""Closed synthetic Stokes drag reference; not a chemical property approval."""
from dataclasses import dataclass
from .model_qualification import reference
import math

POLICY = 'stokes-einstein.ideal-reference.v1'
# Exact synthetic scenario: continuum Newtonian bath, isolated no-slip sphere.
# No inference of applicability to a chemical species is made.
@dataclass(frozen=True, slots=True)
class ReferenceDecision:
    status: str
    reason: str
    diffusivity: float | None = None
    interval: tuple | None = None
    policy: str = POLICY
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    execution_authorized: bool = False
    solver_execution: str = 'NOT_STARTED'


def authorize_reference(*, scenario, exploratory_consent=False, assumed_consent=False):
    """Authorize only the fixed analytical exercise, never solver assignment."""
    if type(scenario) is not str or scenario != POLICY or exploratory_consent is not True or assumed_consent is not True:
        return ReferenceDecision('BLOCKED', 'Exact synthetic reference and both consents required')
    t, eta, radius = 300., .001, 1e-6
    d = reference(t, eta, radius)
    # Independent drag/mobility expression, with exact SI k_B.
    mobility = 1 / (6 * math.pi * eta * radius)
    if not math.isclose(d, 1.380649e-23 * t * mobility, rel_tol=1e-12, abs_tol=0):
        return ReferenceDecision('BLOCKED', 'Arithmetic disagreement')
    lo = reference(299., .0011, 1.1e-6)
    hi = reference(301., .0009, .9e-6)
    if not 0 < lo <= d <= hi or not all(map(math.isfinite, (lo,d,hi))):
        return ReferenceDecision('BLOCKED', 'Invalid reference bounds')
    return ReferenceDecision('IDEAL_REFERENCE_READY', 'Analytical exercise only; no chemical identity or solver assignment', d, (lo,hi))
