"""Stage 2 contracts. JSON boundary is strict; quantities retain original units."""
from dataclasses import dataclass, field, fields, is_dataclass
from enum import StrEnum
from typing import get_type_hints, get_origin, get_args, Union, Any
import types, json, math

class Evidence(StrEnum):
    MEASURED='measured'; LITERATURE='literature'; CALCULATED='calculated'; ESTIMATED='estimated'; ASSUMED='assumed'; UNRESOLVED='unresolved'
class Applicability(StrEnum):
    TARGET='target_conditions'; MATCHED='matched_conditions'; PROXY='proxy'; OUTSIDE='outside_domain'; UNKNOWN='unknown'
class Basis(StrEnum):
    NONE='not_applicable'; MASS='mass_fraction'; VOLUME='volume_fraction'; MOLE='mole_fraction'; MIXTURE='mixture_volume'; ENVIRONMENT='environment_volume'; OIL='oil_volume'; MASS_LOADING='mixture_mass'; UNKNOWN='unknown'; AREA='area'; TOTAL='total'

# unit -> (canonical unit, multiplier, offset)
UNITS={'1':('1',1,0),'%':('1',.01,0),'K':('K',1,0),'degC':('K',1,273.15),'M':('mol/m3',1000,0),'mM':('mol/m3',1,0),'mol/m3':('mol/m3',1,0),'mol/kg':('mol/kg',1,0),'kg':('kg',1,0),'g':('kg',.001,0),'mol':('mol',1,0),'m3':('m3',1,0),'mL':('m3',1e-6,0),'m':('m',1,0),'mm':('m',.001,0),'um':('m',1e-6,0),'m2':('m2',1,0),'cm2':('m2',1e-4,0),'V':('V',1,0),'mV':('V',.001,0),'V/s':('V/s',1,0),'mV/s':('V/s',.001,0),'s':('s',1,0),'m2/s':('m2/s',1,0),'cm2/s':('m2/s',1e-4,0),'m/s':('m/s',1,0),'S/m':('S/m',1,0),'mS/cm':('S/m',.1,0),'ohm':('ohm',1,0),'F/m2':('F/m2',1,0),'F':('F',1,0),'1/s':('1/s',1,0),'kg/m3':('kg/m3',1,0),'Pa s':('Pa s',1,0),'J/mol':('J/mol',1,0),'A':('A',1,0),'A/m2':('A/m2',1,0)}

UNITS.update({'nm':('m',1e-9,0),'mPa s':('Pa s',1e-3,0),'cP':('Pa s',1e-3,0)})
UNITS.update({'1/m':('1/m',1,0),'Pa':('Pa',1,0),'N/m':('N/m',1,0),'mN/m':('N/m',.001,0)})

def decode(t,v):
    origin=get_origin(t); args=get_args(t)
    if t is Any: return v
    if origin in (types.UnionType,Union):
        for a in args:
            try: return decode(a,v)
            except (ValueError,TypeError): pass
        raise ValueError(f'invalid union value {v!r}')
    if origin is list:
        if not isinstance(v,list): raise ValueError('expected list')
        return [decode(args[0],x) for x in v]
    if origin is dict:
        if not isinstance(v,dict): raise ValueError('expected object')
        return {decode(args[0],k):decode(args[1],x) for k,x in v.items()}
    if isinstance(t,type) and issubclass(t,Record): return t.from_dict(v)
    if isinstance(t,type) and issubclass(t,StrEnum): return t(v)
    if t is float:
        if type(v) in (int,float) and math.isfinite(v): return float(v)
        raise ValueError('expected finite number')
    if type(v) is t: return v
    raise ValueError(f'expected {t}, got {v!r}')

def encode(v):
    if isinstance(v,StrEnum): return v.value
    if is_dataclass(v): return {f.name:encode(getattr(v,f.name)) for f in fields(v)}
    if isinstance(v,dict): return {k:encode(x) for k,x in v.items()}
    if isinstance(v,(list,tuple)): return [encode(x) for x in v]
    return v

@dataclass(kw_only=True)
class Record:
    schema_version: str='1.1'
    def __post_init__(self):
        if self.schema_version!='1.1': raise ValueError('unsupported schema version')
        for k,t in get_type_hints(type(self)).items():
            setattr(self,k,decode(t,encode(getattr(self,k))))
    def to_dict(self): return encode(self)
    def to_json(self): return json.dumps(self.to_dict(),sort_keys=True,allow_nan=False)
    @classmethod
    def from_dict(cls,v):
        if not isinstance(v,dict): raise ValueError('expected object')
        if set(v)-set(get_type_hints(cls)): raise ValueError('unknown fields')
        return cls(**{k:decode(get_type_hints(cls)[k],x) for k,x in v.items()})
    @classmethod
    def from_json(cls,s): return cls.from_dict(json.loads(s))

@dataclass(kw_only=True)
class Quantity(Record):
    value: float
    units: str
    basis: Basis
    def __post_init__(self):
        super().__post_init__()
        if self.units not in UNITS: raise ValueError('unsupported unit')
        if not math.isfinite(self.si_value): raise ValueError('nonfinite normalized quantity')
        u=self.si_units
        if u=='mol/m3' and self.basis not in (Basis.MIXTURE,Basis.ENVIRONMENT,Basis.OIL,Basis.UNKNOWN): raise ValueError('explicit concentration volume basis required')
        if u=='mol/kg' and self.basis!=Basis.MASS_LOADING: raise ValueError('mass loading basis required')
        if self.basis in (Basis.MASS,Basis.VOLUME,Basis.MOLE) and (u!='1' or not 0<=self.si_value<=1): raise ValueError('invalid fraction')
        if u in ('mol/m3','mol/kg','kg','mol','m3') and self.si_value<0: raise ValueError('negative amount')
    def normalized(self):
        return {"value":self.si_value,"units":self.si_units,"basis":self.basis.value,"original":self.to_dict()}
    @property
    def si_units(self): return UNITS[self.units][0]
    @property
    def si_value(self):
        _,m,b=UNITS[self.units]; return self.value*m+b

@dataclass(kw_only=True)
class Source(Record):
    source_id: str
    locator: str
    method: str
    version: str
    date: str|None=None
    conditions: dict[str,Any]=field(default_factory=dict)

@dataclass(kw_only=True)
class Uncertainty(Record):
    kind: str='unknown'
    lower: float|None=None
    upper: float|None=None
    correlation_group: str|None=None
    def __post_init__(self):
        super().__post_init__()
        if self.kind not in ('unknown','interval'): raise ValueError('unsupported uncertainty kind')
        if self.kind=='interval' and (self.lower is None or self.upper is None or self.lower>self.upper): raise ValueError('invalid interval')
        if self.kind=='unknown' and (self.lower is not None or self.upper is not None): raise ValueError('unknown uncertainty cannot have bounds')

@dataclass(kw_only=True)
class ParameterRecord(Record):
    name: str
    quantity: Quantity|None
    evidence: Evidence
    applicability: Applicability=Applicability.UNKNOWN
    source: Source|None=None
    uncertainty: Uncertainty=field(default_factory=Uncertainty)
    assumptions: list[str]=field(default_factory=list)
    conflicts: list[str]=field(default_factory=list)
    limitations: list[str]=field(default_factory=list)
    categorical_value: str|None=None
    configuration_path: str|None=None
    origin: str='unspecified'
    active: bool=True
    physical_rule: str='any'
    expected_unit: str|None=None
    dependencies: list[str]=field(default_factory=list)
    applicability_reason: str='not assessed'
    chemical_id: str|None=None
    dependency_roles: dict[str,str]=field(default_factory=dict)
    usage: str='computational'
    def evidence_match_key(self):
        p=type(self).from_json(self.to_json())
        if not p.chemical_id or not p.active or p.evidence==Evidence.UNRESOLVED or p.conflicts or (p.quantity and p.quantity.basis==Basis.UNKNOWN): return None
        return None  # Legacy audit records are not evidence-matching inputs; Stage 3 must establish identity and basis at bundle level.
    def __post_init__(self):
        super().__post_init__()
        if (self.quantity is None and self.categorical_value is None)!=(self.evidence==Evidence.UNRESOLVED): raise ValueError('unresolved must have null quantity')
        if (self.quantity is not None or self.categorical_value is not None) and self.source is None: raise ValueError('resolved value requires source')
        if self.conflicts and (self.quantity is not None or self.categorical_value is not None): raise ValueError('conflict must remain unresolved')
        if self.uncertainty.kind=='interval' and (self.quantity is None or not self.uncertainty.lower<=self.quantity.value<=self.uncertainty.upper): raise ValueError('interval must contain original value')

        if self.quantity is not None and self.categorical_value is not None: raise ValueError('ambiguous value')
        if self.origin not in ('unspecified','supplied','defaulted','effective'): raise ValueError('invalid origin')
        if self.physical_rule not in ('any','positive','nonnegative','fraction','positive_fraction','open_fraction','at_least_one','positive_integer'): raise ValueError('unknown physical rule')
        if self.quantity is not None:
            if self.expected_unit is not None and self.quantity.si_units!=self.expected_unit: raise ValueError('wrong dimension')
            vals=[self.quantity.si_value]
            if self.uncertainty.kind=='interval': vals.extend(self.normalized_uncertainty().values())
            for v in vals:
                ok={'any':True,'positive':v>0,'nonnegative':v>=0,'fraction':0<=v<=1,'positive_fraction':0<v<=1,'open_fraction':0<v<1,'at_least_one':v>=1,'positive_integer':v>=1 and float(v).is_integer()}[self.physical_rule]
                if not math.isfinite(v) or not ok: raise ValueError('physical bounds violated')
    def normalized_uncertainty(self):
        if self.uncertainty.kind=='unknown': return None
        _,m,b=UNITS[self.quantity.units]
        return {'lower':self.uncertainty.lower*m+b,'upper':self.uncertainty.upper*m+b}

@dataclass(kw_only=True)
class ParameterBundle(Record):
    parameters: list[ParameterRecord]
    def validated_snapshot(self):
        return type(self).from_json(self.to_json())
    def __post_init__(self):
        super().__post_init__()
        if len({p.name for p in self.parameters})!=len(self.parameters): raise ValueError('duplicate parameter names')

@dataclass(kw_only=True)
class Component(Record):
    name: str
    chemical_id: str|None=None
    amount: Quantity
    purity: float|None=None
    density: Quantity|None=None
    def __post_init__(self):
        super().__post_init__()
        if self.purity is not None and not 0<=self.purity<=1: raise ValueError('invalid purity')
        if self.density is not None and (self.density.si_units!='kg/m3' or self.density.si_value<=0): raise ValueError('invalid density')

@dataclass(kw_only=True)
class Formulation(Record):
    components: list[Component]
    temperature: Quantity
    redox_loading: Quantity|None=None
    preparation: str|None=None
    water_quality: str|None=None
    additives: list[str]=field(default_factory=list)
    def __post_init__(self):
        super().__post_init__()
        if self.temperature.si_units!='K' or self.temperature.si_value<=0: raise ValueError('invalid temperature')
        fractions=[c.amount for c in self.components if c.amount.basis in (Basis.MASS,Basis.VOLUME,Basis.MOLE)]
        if fractions and (len(fractions)!=len(self.components) or len({q.basis for q in fractions})!=1 or abs(sum(q.si_value for q in fractions)-1)>1e-6): raise ValueError('ambiguous or incomplete feed fractions')

@dataclass(kw_only=True)
class Experiment(Record):
    electrode_material: str
    geometry: str
    reference_electrode: str
    start: Quantity
    vertex: Quantity
    end: Quantity
    scan_rate: Quantity
    cycles: int
    geometry_inputs: dict[str,Quantity]=field(default_factory=dict)
    initial_reduced_fraction: float|None=None
    surface_treatment: str|None=None
    counter_configuration: str|None=None
    compensation: str|None=None
    def __post_init__(self):
        super().__post_init__()
        if any(q.si_units!='V' for q in (self.start,self.vertex,self.end)) or self.scan_rate.si_units!='V/s' or self.scan_rate.si_value<=0 or self.cycles<1: raise ValueError('invalid waveform')
        a,b,c=[q.si_value for q in (self.start,self.vertex,self.end)]
        if (b-a)*(c-b)>=0 or (self.cycles>1 and a!=c): raise ValueError('invalid reversal')
        if self.initial_reduced_fraction is not None and not 0<=self.initial_reduced_fraction<=1: raise ValueError('invalid initial fraction')

@dataclass(kw_only=True)
class SpeciesTerm(Record):
    species_id: str
    coefficient: int
    charge: int|None=None
    atoms: dict[str,int]|None=None
    def __post_init__(self):
        super().__post_init__()
        if not self.coefficient or (self.atoms is not None and any(n<=0 for n in self.atoms.values())): raise ValueError('invalid stoichiometry')

@dataclass(kw_only=True)
class Reaction(Record):
    reaction_id: str|None=None
    terms: list[SpeciesTerm]=field(default_factory=list)
    electrons: int
    confirmed: bool=False
    reference_electrode: str
    standard_state: str|None=None
    activity_convention: str|None=None
    source: Source|None=None
    phase_applicability: str|None=None
    def __post_init__(self):
        super().__post_init__()
        if self.electrons<1: raise ValueError('invalid electron count')
        if self.terms and all(t.charge is not None for t in self.terms) and sum(t.coefficient*t.charge for t in self.terms)!=-self.electrons: raise ValueError('charge imbalance for reduction')
        if self.terms and all(t.atoms is not None for t in self.terms):
            for atom in {a for t in self.terms for a in t.atoms}:
                if sum(t.coefficient*t.atoms.get(atom,0) for t in self.terms): raise ValueError('atom imbalance')
        if self.confirmed and not (self.reaction_id and self.terms and self.source and self.standard_state and self.activity_convention): raise ValueError('confirmation requires reaction evidence and conventions')

@dataclass(kw_only=True)
class PhaseAssessment(Record):
    morphology: str='unknown'
    macroscopic_phase_count: int|None=None
    observed_phase_fractions: dict[str,float]=field(default_factory=dict)
    transport_environment_fractions: dict[str,float]=field(default_factory=dict)
    electrode_environment: str|None=None
    source: Source|None=None
    assumptions: list[str]=field(default_factory=list)
    def __post_init__(self):
        super().__post_init__()
        if self.morphology not in ('unknown','O/W','W/O','bicontinuous','multiphase'): raise ValueError('unknown morphology label')
        if self.morphology!='unknown' and self.source is None: raise ValueError('morphology requires evidence')
        for f in (self.observed_phase_fractions,self.transport_environment_fractions):
            if f and (min(f.values())<0 or abs(sum(f.values())-1)>1e-6): raise ValueError('invalid phase fractions')
        if self.observed_phase_fractions and self.source is None: raise ValueError('observed fractions require evidence')
        if self.macroscopic_phase_count is not None and (self.macroscopic_phase_count<1 or self.source is None): raise ValueError('phase count requires evidence')
        if self.electrode_environment is not None and self.electrode_environment not in self.transport_environment_fractions: raise ValueError('unknown electrode environment')

@dataclass(kw_only=True)
class RunPolicy(Record):
    allow_exploratory: bool
    required_evidence: list[Evidence]=field(default_factory=list)
    uncertainty_mode: str='none'
    verification_requested: bool=False
    failure_policy: str='fail_closed'

@dataclass(kw_only=True)
class SimulationResultRecord(Record):
    run_id: str
    configuration_json: str
    configuration_sha256: str
    data: dict[str,Any]
    numerical_quality: dict[str,Any]
    provenance: dict[str,Any]
    status: str='COMPLETED'
    readiness: str='EXPLORATORY_ONLY'
    validation_level: str='NOT_VALIDATED'
    parameters: ParameterBundle|None=None
    assumptions: list[str]=field(default_factory=list)
    readiness_reasons: list[str]=field(default_factory=list)
    def __post_init__(self):
        super().__post_init__()
        import hashlib
        if hashlib.sha256(self.configuration_json.encode()).hexdigest()!=self.configuration_sha256: raise ValueError('configuration hash mismatch')
        if self.readiness!='EXPLORATORY_ONLY' or self.validation_level!='NOT_VALIDATED': raise ValueError('Stage 2 adapter cannot confer predictive readiness')
