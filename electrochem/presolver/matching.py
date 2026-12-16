"""Offline exact matching against explicitly reviewed local records. No solver integration."""
from dataclasses import dataclass, field
from .contracts import PropertyKind, PropertyRequest
from ..domain.schemas import Record, Source, ParameterRecord, Evidence, Applicability, Basis, ParameterBundle

# Conservative common context requirements; additional property-specific dependencies.
REQUIRED={
 PropertyKind.PHASE: ('formulation','temperature'),
 PropertyKind.DIFFUSIVITY: ('formulation','temperature','environment'),
 PropertyKind.PARTITION: ('formulation','temperature','environment','reference_environment'),
 PropertyKind.EXCHANGE: ('formulation','temperature','environment','reference_environment','partition'),
 PropertyKind.CONDUCTIVITY: ('formulation','temperature','environment'),
 PropertyKind.FORMAL_POTENTIAL: ('formulation','temperature','reaction','reference_electrode'),
 PropertyKind.KINETICS: ('formulation','temperature','reaction','electrode_material','environment'),
}
UNITS={PropertyKind.DIFFUSIVITY:'m2/s',PropertyKind.PARTITION:'1',PropertyKind.EXCHANGE:'1/s',PropertyKind.CONDUCTIVITY:'S/m',PropertyKind.FORMAL_POTENTIAL:'V',PropertyKind.KINETICS:'m/s'}

@dataclass(kw_only=True)
class ChemicalIdentity(Record):
    chemical_id:str
    source:Source
    verification_state:str='unverified'
    review:Source|None=None
    def __post_init__(self):
        super().__post_init__()
        if self.verification_state not in ('unverified','verified'): raise ValueError('identity state')
        if self.verification_state=='verified' and (not self.review or not self.review.locator.strip() or not self.review.method.strip()): raise ValueError('verification record required')

@dataclass(kw_only=True)
class MatchScope(Record):
    route_id:str
    identity:ChemicalIdentity
    basis:Basis
    dependencies:dict[str,str]
    qualification:Source|None=None

@dataclass(kw_only=True)
class CuratedEvidence(Record):
    request:PropertyRequest
    scope:MatchScope
    property:ParameterRecord

@dataclass(kw_only=True)
class MatchResult(Record):
    status:str
    reasons:list[str]=field(default_factory=list)
    candidates:list[CuratedEvidence]=field(default_factory=list)

# Qualification is an explicit offline trust boundary: no production routes certified yet.
def match(request, scope, bundle, records, *, qualified_routes=()):
    return MatchResult(status='unresolved', reasons=['retired_interface_use_qualification_match_production'])
