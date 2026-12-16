"""Stage 4A: observation-only assessment. Never consumed by the solver."""
from dataclasses import dataclass, field
from enum import StrEnum
import hashlib
from .schemas import Record, Quantity, Basis, Source, Uncertainty, Applicability, Formulation, PhaseAssessment

class State(StrEnum):
    KNOWN='known'; UNKNOWN='unknown'; NOT_MEASURED='not_measured'; CONFLICTING='conflicting'; OUT_OF_SCOPE='out_of_scope'

@dataclass(kw_only=True)
class Conditions(Record):
    temperature: Quantity
    preparation: str
    equilibration: str
    pressure_description: str
    def __post_init__(self):
        super().__post_init__()
        if self.temperature.si_units!='K' or self.temperature.si_value<=0 or not all(x.strip() for x in (self.preparation,self.equilibration,self.pressure_description)): raise ValueError('incomplete conditions')

@dataclass(kw_only=True)
class Observation(Record):
    state: State=State.UNKNOWN
    label: str|None=None
    quantity: Quantity|None=None
    source: Source|None=None
    conditions: Conditions|None=None
    applicability: Applicability=Applicability.UNKNOWN
    uncertainty: Uncertainty=field(default_factory=Uncertainty)
    reasons: list[str]=field(default_factory=list)
    def __post_init__(self):
        super().__post_init__()
        if self.state==State.KNOWN:
            if (self.label is None)==(self.quantity is None) or not self.source or not self.conditions: raise ValueError('known observation requires one value and evidence')
            if not all(x.strip() for x in (self.source.source_id,self.source.locator,self.source.method,self.source.version)): raise ValueError('incomplete source')
            if self.label is not None and not self.label.strip(): raise ValueError('empty label')
        elif self.label is not None or self.quantity is not None: raise ValueError('unresolved observation cannot carry value')
        if self.uncertainty.kind=='interval' and (self.quantity is None or not self.uncertainty.lower<=self.quantity.value<=self.uncertainty.upper): raise ValueError('invalid observation bounds')

@dataclass(kw_only=True)
class FeedComponent(Record):
    name: str
    amount: Quantity
    chemical_id: str|None=None
    identity_state: State=State.UNKNOWN
    source: Source|None=None
    def __post_init__(self):
        super().__post_init__()
        if not self.name.strip() or (self.identity_state==State.KNOWN and (not self.chemical_id or not self.source)): raise ValueError('invalid feed identity')

@dataclass(kw_only=True)
class ObservedPhase(Record):
    phase_id: str
    fraction: Observation=field(default_factory=Observation)
    composition: dict[str,Observation]=field(default_factory=dict)
    local_viscosity: Observation=field(default_factory=Observation)
    def __post_init__(self):
        super().__post_init__()
        if not self.phase_id.strip(): raise ValueError('empty phase id')
        _fractions([self.fraction],False)
        _fractions(list(self.composition.values()),False)
        q=self.local_viscosity.quantity
        if self.local_viscosity.state==State.KNOWN and (q is None or q.si_units!='Pa s' or q.si_value<=0 or q.basis!=Basis.NONE): raise ValueError('invalid local viscosity')

def _fractions(obs,complete):
    qs=[o.quantity for o in obs if o.state==State.KNOWN]
    if any(q is None or q.si_units!='1' or q.basis not in (Basis.MASS,Basis.VOLUME,Basis.MOLE) for q in qs): raise ValueError('explicit fraction basis required')
    if len({q.basis for q in qs})>1 or sum(q.si_value for q in qs)>1+1e-6: raise ValueError('inconsistent fraction basis or sum')
    if complete and qs and len(qs)==len(obs) and abs(sum(q.si_value for q in qs)-1)>1e-6: raise ValueError('complete fractions must sum to one')

@dataclass(kw_only=True)
class TransportEnvironment(Record):
    environment_id: str
    configured_fraction: Quantity
    origin: str='configured_numerical_only'
    def __post_init__(self):
        super().__post_init__()
        if self.origin!='configured_numerical_only' or self.configured_fraction.basis!=Basis.VOLUME: raise ValueError('numerical environment fraction requires volume basis')

@dataclass(kw_only=True)
class AssessmentRequest(Record):
    contract_revision: str='4A.1'
    feed: list[FeedComponent]
    conditions: Conditions|None=None
    phase_count: list[Observation]=field(default_factory=list)
    morphology: list[Observation]=field(default_factory=list)
    phases: list[ObservedPhase]=field(default_factory=list)
    environments: list[TransportEnvironment]=field(default_factory=list)
    droplet_size: Observation=field(default_factory=Observation)
    partitioning: dict[str,Observation]=field(default_factory=dict)
    legacy_phase_snapshot: PhaseAssessment|None=None
    def __post_init__(self):
        super().__post_init__()
        if self.contract_revision!='4A.1': raise ValueError('unsupported assessment revision')
        for ids in ([x.name for x in self.feed],[x.phase_id for x in self.phases],[x.environment_id for x in self.environments]):
            if len(ids)!=len(set(ids)): raise ValueError('duplicate identifier')
        _fractions([p.fraction for p in self.phases],False)

@dataclass(kw_only=True)
class PhaseMapRecord(Record):
    map_id: str
    version: str
    source: Source
    feed_sha256: str
    conditions: Conditions
    applicability: Applicability
    phase_count: Observation
    morphology: Observation
    def __post_init__(self):
        super().__post_init__()
        if not all(x.strip() for x in (self.map_id,self.version,self.source.source_id,self.source.locator,self.source.method,self.source.version)): raise ValueError('missing map provenance')
        if len(self.feed_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.feed_sha256): raise ValueError('invalid feed hash')

def feed_hash(request):
    import json
    return hashlib.sha256(json.dumps([x.to_dict() for x in request.feed],sort_keys=True).encode()).hexdigest()

@dataclass(kw_only=True)
class AssessmentResult(Record):
    request: AssessmentRequest
    phase_count: Observation
    morphology: Observation
    reasons: list[str]
    maps: list[PhaseMapRecord]=field(default_factory=list)
    status: str='unresolved'
    solver_authorized: bool=False
    def __post_init__(self):
        super().__post_init__()
        if self.solver_authorized: raise ValueError('solver authorization prohibited')

def assess(request, maps=()):
    r=AssessmentRequest.from_json(request.to_json()); maps=[PhaseMapRecord.from_json(m.to_json()) for m in maps]
    reasons=[]; counts=list(r.phase_count); morph=list(r.morphology)
    for m in maps:
        if m.feed_sha256!=feed_hash(r) or r.conditions is None or m.conditions.to_json()!=r.conditions.to_json() or m.applicability not in (Applicability.TARGET,Applicability.MATCHED):
            reasons.append('phase_map_out_of_scope:'+m.map_id); continue
        counts.append(m.phase_count); morph.append(m.morphology)
    def resolve(items,kind):
        if any(o.state==State.CONFLICTING for o in items): return Observation(state=State.CONFLICTING,reasons=['explicit conflict'])
        valid=[]
        for o in items:
            if o.state!=State.KNOWN: continue
            if r.conditions is None or o.conditions.to_json()!=r.conditions.to_json() or o.applicability not in (Applicability.TARGET,Applicability.MATCHED):
                reasons.append(kind+':conditions_or_applicability_mismatch'); continue
            if kind=='count':
                if o.source.method not in ('direct_phase_observation','validated_phase_map','direct_morphology_observation'):
                    reasons.append('unsupported_phase_count_evidence'); continue
                q=o.quantity
                if q is None or q.si_units!='1' or q.basis!=Basis.NONE or q.si_value<1 or not q.si_value.is_integer(): reasons.append('invalid_phase_count'); continue
                key=q.si_value
            else:
                if o.label not in ('O/W','W/O','bicontinuous','multiphase') or o.source.method not in ('direct_morphology_observation','validated_phase_map'):
                    reasons.append('unsupported_morphology_evidence'); continue
                key=o.label
            valid.append((key,o))
        if len({k for k,o in valid})>1: return Observation(state=State.CONFLICTING,reasons=['incompatible observations'])
        if valid: return valid[0][1]
        return Observation(state=State.OUT_OF_SCOPE if any(o.state==State.OUT_OF_SCOPE for o in items) else State.NOT_MEASURED if items and all(o.state==State.NOT_MEASURED for o in items) else State.UNKNOWN,reasons=['no applicable observation'])
    c=resolve(counts,'count'); m=resolve(morph,'morphology')
    if c.state==State.KNOWN and r.phases and c.quantity.si_value!=len(r.phases): c=Observation(state=State.CONFLICTING,reasons=['phase inventory disagrees with count'])
    if c.state==State.KNOWN and r.phases:
        try: _fractions([p.fraction for p in r.phases],True)
        except ValueError: reasons.append('inconsistent_complete_phase_fractions')
    for key,o in [('phase_count',c),('morphology',m)]:
        if o.state!=State.KNOWN: reasons.append(key+':'+o.state.value)
    return AssessmentResult(request=r,phase_count=c,morphology=m,reasons=reasons,maps=maps,status='assessed' if not reasons else 'unresolved')

def from_legacy_config(config):
    from .model_bridge import legacy_assessment
    return legacy_assessment(config)

def migrate_legacy_phase(formulation,phase):
    """Old phase labels lack measurement conditions: retain only feed and numerical context."""
    f=Formulation.from_json(formulation.to_json()); p=PhaseAssessment.from_json(phase.to_json())
    return AssessmentRequest(legacy_phase_snapshot=p,feed=[FeedComponent(name=x.name,amount=x.amount,chemical_id=x.chemical_id) for x in f.components],environments=[TransportEnvironment(environment_id=k,configured_fraction=Quantity(value=v,units='1',basis=Basis.VOLUME)) for k,v in sorted(p.transport_environment_fractions.items())],phase_count=[Observation(reasons=['legacy observation lacks qualified conditions; original retained in legacy_phase_snapshot'])],morphology=[Observation(reasons=['legacy morphology requires requalification'])])
