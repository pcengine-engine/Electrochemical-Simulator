"""Versioned offline property screening registry; not solver authorization."""
from dataclasses import dataclass
from types import MappingProxyType
from ..presolver.estimation import EstimateRequest, estimate
from ..presolver.stokes_einstein import DiffusivityRequest, screen

@dataclass(frozen=True, slots=True)
class ModelSpec:
    identifier: str
    dependencies: tuple[str, ...]
    scope: str
    request_type: type
    authorization: str = 'SCREENING_ONLY'

REGISTRY = MappingProxyType({s.identifier: s for s in (
    ModelSpec('stokes_einstein', ('temperature','viscosity','hydrodynamic_radius'), 'homogeneous dilute tracer', DiffusivityRequest),
    ModelSpec('conductivity', ('{ion}/charge','{ion}/D','{ion}/c','T','fraction','tortuosity','correlation'), 'Nernst–Einstein screening', EstimateRequest),
    ModelSpec('partition', ('charge','dG','gamma_ref','gamma_target','dphi','T'), 'declared compatible standard states', EstimateRequest),
    ModelSpec('resistance', ('kappa','spacing','area','geometry_factor'), 'declared geometry', EstimateRequest),
    ModelSpec('distribution', ('{environment}/fraction','{environment}/K','total'), 'local equilibrium', EstimateRequest),
    ModelSpec('feed_volume', ('{environment}/w','{environment}/density'), 'additive component volumes', EstimateRequest),
    ModelSpec('fast_exchange_diffusion', ('{environment}/fraction','{environment}/K','{environment}/D'), 'local equilibrium and fast exchange limit', EstimateRequest),
)})

def screen_model(identifier, request):
    """Dispatch only exact registered requests; provider owns scientific checks."""
    spec = REGISTRY.get(identifier)
    if spec is None or type(request) is not spec.request_type:
        raise ValueError('unsupported model or request type')
    if spec.request_type is DiffusivityRequest:
        return (screen(request),)
    if request.model != identifier:
        raise ValueError('model identifier mismatch')
    return tuple(estimate(request))
