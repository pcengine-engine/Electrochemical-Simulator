"""Configuration-bound proxy screening; not evidence approval or solver assignment."""
from dataclasses import dataclass
from .interpretation import interpret, parse, dump
from .evidence import digest, screen_diffusivity, ScreeningReview
from ..presolver.stokes_einstein import DiffusivityRequest
from ..domain.schemas import ParameterRecord

@dataclass(frozen=True, slots=True)
class BoundScreening:
    configuration_sha256: str
    species_id: str
    phase: str
    dependency_hashes: tuple[tuple[str, str], ...]
    screening: ScreeningReview
    property_resolution: str = 'NOT_AUTHORIZED'
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False


def bind_diffusivity(raw, species_id, request, fmt='json'):
    result = interpret(raw, fmt)
    if not result.proposal or not result.normalized_request_json or result.errors or result.missing:
        raise ValueError('complete validated configuration required')
    if type(request) is not DiffusivityRequest:
        raise TypeError('expected DiffusivityRequest')
    r = DiffusivityRequest.from_json(request.to_json())
    config = parse(result.normalized_request_json, 'json')
    species = [s for s in config['species'] if s['species_id'] == species_id]
    if len(species) != 1 or not r.identity:
        raise ValueError('unique explicit species identity required')
    s = species[0]
    if (r.identity.chemical_id != species_id or r.phase != s['phase'] or
        r.identity.state != s['identity_state'] or r.identity.source.to_dict() != s['identity_source']):
        raise ValueError('identity or phase mismatch')
    by = {p.name: p for p in r.inputs.parameters}
    if set(by) != {'temperature', 'viscosity', 'hydrodynamic_radius'}:
        raise ValueError('exact dependency set required')
    if any(p.conflicts for p in by.values()):
        raise ValueError('conflicting dependency')
    if by['temperature'].to_json() != ParameterRecord.from_dict(config['temperature']).to_json():
        raise ValueError('temperature record mismatch')
    screened = screen_diffusivity(r)
    return BoundScreening(digest(result.normalized_request_json), species_id, r.phase,
                          tuple(sorted((n, digest(p.to_json())) for n,p in by.items())), screened)
