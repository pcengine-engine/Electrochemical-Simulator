"""Typed v1 formulation request and evidence records."""

from dataclasses import dataclass, field
from typing import Any

from ...domain.schemas import Experiment, ParameterRecord, PhaseAssessment, Quantity, Reaction, Record, RunPolicy
from ..qualification import digest, sourced
from .registry import ROLES


VERSION = 'formulation-intelligence.v1'


@dataclass(kw_only=True)
class Ingredient(Record):
    query: str
    chemical_id: str | None = None
    role: str = 'unknown'
    additional_roles: list[str] = field(default_factory=list)
    confirmed: bool = False
    amount: Quantity | None = None
    density: Quantity | None = None

    def __post_init__(self):
        super().__post_init__()
        if not self.query.strip() or self.role not in ROLES:
            raise ValueError('Supply a chemical query and a supported constituent role')
        if (len(set(self.additional_roles)) != len(self.additional_roles)
                or any(role not in ROLES or role in (self.role, 'unknown') for role in self.additional_roles)
                or (self.additional_roles and self.role == 'unknown')):
            raise ValueError('Additional roles must be supported, distinct and paired with a primary role')
        if self.confirmed and (not self.chemical_id or self.role == 'unknown'):
            raise ValueError('Confirmation requires a selected chemical and role')

    @property
    def roles(self):
        return {self.role, *self.additional_roles}


@dataclass(kw_only=True)
class BulkIon(Record):
    chemical_id: str
    charge: int
    concentration: Quantity


@dataclass(kw_only=True)
class EvidenceRecord(Record):
    context_sha256: str
    property: ParameterRecord
    quality: str
    license: str

    def __post_init__(self):
        super().__post_init__()
        if (len(self.context_sha256) != 64 or any(c not in '0123456789abcdef' for c in self.context_sha256)
                or not self.quality.strip() or not self.license.strip() or not sourced(self.property.source)):
            raise ValueError('Evidence requires an exact scope, source, quality and license')

    @property
    def content_sha256(self):
        return digest(self.to_dict())


@dataclass(kw_only=True)
class PropertyScreen(Record):
    target: str
    method: str
    domain: str
    inputs: dict[str, Any]


@dataclass(kw_only=True)
class FormulationCandidate(Record):
    candidate_id: str
    ingredients: list[Ingredient]
    temperature: Quantity | None = None
    preparation: str | None = None
    redox_loading: Quantity | None = None
    phase: PhaseAssessment | None = None
    domain: str = 'unknown'
    ions: list[BulkIon] = field(default_factory=list)
    evidence: list[EvidenceRecord] = field(default_factory=list)
    screens: list[PropertyScreen] = field(default_factory=list)

    def __post_init__(self):
        super().__post_init__()
        if not self.candidate_id.strip() or not self.ingredients:
            raise ValueError('A candidate needs an ID and at least one constituent')


@dataclass(kw_only=True)
class FormulationRequest(Record):
    objective: str
    candidates: list[FormulationCandidate]
    experiment: Experiment | None = None
    reaction: Reaction | None = None
    policy: RunPolicy = field(default_factory=lambda: RunPolicy(allow_exploratory=False))
    forbidden_chemical_ids: list[str] = field(default_factory=list)
    observations: list[str] = field(default_factory=list)
    version: str = VERSION

    def __post_init__(self):
        super().__post_init__()
        if self.version != VERSION or not self.objective.strip() or not self.candidates:
            raise ValueError('A v1 formulation request needs an objective and candidates')
        ids = [candidate.candidate_id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError('Candidate IDs must be unique')


def context_hash(request, candidate):
    formulation = candidate.to_dict()
    del formulation['evidence']
    del formulation['screens']
    return digest({
        'version': VERSION,
        'formulation': formulation,
        'experiment': request.experiment.to_dict() if request.experiment else None,
        'reaction': request.reaction.to_dict() if request.reaction else None,
    })
