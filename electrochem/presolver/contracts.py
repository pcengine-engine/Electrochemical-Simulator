"""Offline, fail-closed property provider contracts. No numerical candidates."""
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol
from ..domain.schemas import (Record, ParameterBundle, ParameterRecord, Evidence,
    Applicability, Basis, Source, PhaseAssessment, Formulation, Experiment, Reaction)

class PropertyKind(StrEnum):
    PHASE='phase_assessment'; DIFFUSIVITY='diffusivity'; PARTITION='partitioning'
    EXCHANGE='exchange'; CONDUCTIVITY='conductivity'; FORMAL_POTENTIAL='formal_potential'; KINETICS='kinetics'

class Blocker(StrEnum):
    COVERAGE='B01_route_coverage_not_qualified'
    IDENTITY='B02_chemical_identity_not_verified'
    BASIS='B03_concentration_basis_not_qualified'
    DEPENDENCIES='B04_dependency_graph_not_qualified'
    DISABLED='stage_3a_resolution_disabled'

@dataclass(kw_only=True)
class ProviderContext(Record):
    formulation: Formulation
    experiment: Experiment
    reaction: Reaction
    phase: PhaseAssessment
    parameters: ParameterBundle
    route: str
    configuration_sha256: str
    def __post_init__(self):
        super().__post_init__()
        if len(self.configuration_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.configuration_sha256): raise ValueError('invalid configuration hash')
        if not self.route.strip(): raise ValueError('route required')

@dataclass(kw_only=True)
class PropertyRequest(Record):
    kind: PropertyKind
    target_id: str
    chemical_id: str|None=None
    environment: str|None=None
    reference_environment: str|None=None
    basis: Basis=Basis.UNKNOWN
    dependency_ids: list[str]=field(default_factory=list)
    def __post_init__(self):
        super().__post_init__()
        if not self.target_id.strip(): raise ValueError('target required')
        if len(set(self.dependency_ids))!=len(self.dependency_ids): raise ValueError('duplicate dependencies')

@dataclass(kw_only=True)
class ProviderOutput(Record):
    request: PropertyRequest
    context: ProviderContext
    provider: Source
    reasons: list[Blocker]
    unresolved: ParameterRecord
    phase_assessment: PhaseAssessment|None=None
    def __post_init__(self):
        super().__post_init__()
        if set(self.reasons)!=set(Blocker): raise ValueError('all scaffold blockers required')
        if self.unresolved.evidence!=Evidence.UNRESOLVED or self.unresolved.applicability!=Applicability.UNKNOWN or self.unresolved.name!=self.request.target_id: raise ValueError('unresolved output required')
        if self.unresolved.source is not None or self.unresolved.chemical_id!=self.request.chemical_id: raise ValueError('no property evidence or identity promotion')
        if self.request.kind==PropertyKind.PHASE:
            if self.phase_assessment is None or self.phase_assessment.morphology!='unknown' or self.phase_assessment.observed_phase_fractions or self.phase_assessment.macroscopic_phase_count is not None or self.phase_assessment.source is not None: raise ValueError('phase must remain unknown')
        elif self.phase_assessment is not None: raise ValueError('unexpected phase output')
    def validated_snapshot(self): return type(self).from_json(self.to_json())

class PropertyProvider(Protocol):
    def assess(self, context: ProviderContext, request: PropertyRequest) -> ProviderOutput: ...

class UnresolvedProvider:
    """One scaffold implementation for each typed property kind; never selects values."""
    def __init__(self, kind: PropertyKind): self.kind=PropertyKind(kind)
    def assess(self, context: ProviderContext, request: PropertyRequest) -> ProviderOutput:
        context=ProviderContext.from_json(context.to_json())
        context.parameters.validated_snapshot()
        request=PropertyRequest.from_json(request.to_json())
        if request.kind!=self.kind: raise ValueError('provider kind mismatch')
        return ProviderOutput(request=request,context=context,
            provider=Source(source_id='stage3a:'+self.kind.value,locator='electrochem/presolver/contracts.py',method='unresolved scaffold; not property evidence',version='1.0'),
            reasons=list(Blocker),unresolved=ParameterRecord(name=request.target_id,quantity=None,evidence=Evidence.UNRESOLVED,chemical_id=request.chemical_id,dependencies=request.dependency_ids,applicability_reason='; '.join(Blocker),limitations=['No evidence retrieval, matching or resolution performed.']),
            phase_assessment=PhaseAssessment(assumptions=['No phase assessment performed.']) if self.kind==PropertyKind.PHASE else None)
