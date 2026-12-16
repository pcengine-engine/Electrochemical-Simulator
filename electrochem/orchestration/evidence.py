"""Opt-in 7C evidence inventory and offline screening; never resolves solver inputs."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from ..domain.schemas import ParameterRecord
from ..presolver.stokes_einstein import DiffusivityRequest, screen
from ..provenance_registry.gate import load_registry
from .interpretation import interpret, walk, parse

VERSION = 'property.integration.1'

def digest(raw):
    return sha256(raw.encode()).hexdigest()

@dataclass(frozen=True, slots=True)
class EvidenceEntry:
    path: str
    record_json: str
    record_sha256: str
    source_id: str | None
    registry_identifier_present: bool
    status: str = 'DECLARED_ONLY'

@dataclass(frozen=True, slots=True)
class EvidenceReview:
    interpretation: object
    entries: tuple[EvidenceEntry, ...]
    registry_sha256: str
    status: str
    version: str = VERSION
    property_resolution: str = 'NOT_AUTHORIZED'
    solver_execution: str = 'NOT_STARTED'
    numerical_screening: str = 'NOT_ESTABLISHED'
    physical_applicability: str = 'NOT_ASSESSED'
    experimental_validity: str = 'NOT_VALIDATED'
    overall_readiness: str = 'NOT_ESTABLISHED'
    predictive_authorized: bool = False


def review(raw, fmt='json'):
    """Revalidate input, inventory only complete requests; registry membership is not approval."""
    result = interpret(raw, fmt)
    path = Path(__file__).resolve().parents[1] / 'provenance_registry' / 'registry.json'
    before = path.read_bytes()
    registry = load_registry(path)
    if path.read_bytes() != before:
        raise ValueError('registry changed during read')
    ids = {d.id for d in registry.datasets}
    entries = []
    if result.normalized_request_json is not None:
        for loc, obj in walk(parse(result.normalized_request_json, 'json')):
            if isinstance(obj, dict) and {'name','quantity','evidence','applicability','uncertainty'} <= obj.keys():
                p = ParameterRecord.from_dict(obj)
                raw_record = p.to_json()
                sid = p.source.source_id if p.source else None
                entries.append(EvidenceEntry(loc, raw_record, digest(raw_record), sid, sid in ids))
    return EvidenceReview(result, tuple(entries), sha256(before).hexdigest(),
                          'DECLARATIONS_INVENTORIED' if result.proposal else 'BLOCKED_INPUT')

@dataclass(frozen=True, slots=True)
class ScreeningReview:
    request_json: str
    request_sha256: str
    result_json: str
    result_sha256: str
    status: str
    version: str = VERSION
    solver_assignment_authorized: bool = False
    predictive_authorized: bool = False
    experimental_validity: str = 'NOT_VALIDATED'


def screen_diffusivity(request):
    """Separate screening context, not bound to or applicable to any solver configuration."""
    if type(request) is not DiffusivityRequest:
        raise TypeError('expected existing DiffusivityRequest')
    raw = request.to_json()
    candidate = screen(DiffusivityRequest.from_json(raw))
    out = candidate.to_json()
    return ScreeningReview(raw, digest(raw), out, digest(out),
                           'UNRESOLVED' if candidate.quantity is None else 'PROXY_ONLY')
