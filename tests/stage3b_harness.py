"""Offline exact matching against explicitly reviewed local records. No solver integration."""
from dataclasses import dataclass, field
from electrochem.presolver.contracts import PropertyKind, PropertyRequest
from electrochem.domain.schemas import Record, Source, ParameterRecord, Evidence, Applicability, Basis, ParameterBundle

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
    request=PropertyRequest.from_json(request.to_json()); scope=MatchScope.from_json(scope.to_json())
    bundle=ParameterBundle.from_json(bundle.to_json())
    reasons=[]
    if scope.route_id not in qualified_routes or scope.qualification is None: reasons.append('route_not_qualified')
    if scope.identity.verification_state!='verified' or scope.identity.chemical_id!=request.chemical_id: reasons.append('identity_not_verified')
    if scope.basis==Basis.UNKNOWN or request.basis!=scope.basis: reasons.append('basis_unknown_or_incompatible')
    by_id={p.name:p for p in bundle.parameters}
    if set(scope.dependencies)!=set(REQUIRED[request.kind]) or set(scope.dependencies.values())!=set(request.dependency_ids): reasons.append('dependency_map_incomplete')
    for ident in scope.dependencies.values():
        p=by_id.get(ident)
        if p is None or p.conflicts or p.evidence not in (Evidence.MEASURED,Evidence.LITERATURE) or p.applicability not in (Applicability.TARGET,Applicability.MATCHED) or not p.active or (p.quantity and p.quantity.basis==Basis.UNKNOWN): reasons.append('dependency_not_qualified:'+ident)
    if reasons:return MatchResult(status='unresolved',reasons=reasons)
    found=[]
    for raw in records:
        e=CuratedEvidence.from_json(raw.to_json()); p=e.property
        if e.request.to_json()!=request.to_json() or e.scope.to_json()!=scope.to_json():continue
        if p.name!=request.target_id or p.chemical_id!=request.chemical_id or p.conflicts or p.evidence not in (Evidence.MEASURED,Evidence.LITERATURE) or p.applicability not in (Applicability.TARGET,Applicability.MATCHED) or not p.active or p.source is None or not p.source.locator.strip():continue
        if request.kind not in UNITS or p.quantity is None or p.quantity.si_units!=UNITS[request.kind] or p.quantity.basis==Basis.UNKNOWN:continue
        if request.kind in (PropertyKind.DIFFUSIVITY,PropertyKind.PARTITION,PropertyKind.CONDUCTIVITY,PropertyKind.KINETICS) and p.quantity.si_value<=0:continue
        if request.kind==PropertyKind.EXCHANGE and p.quantity.si_value<0:continue
        found.append(e)
    found.sort(key=lambda e:e.to_json())
    if not found:return MatchResult(status='unresolved',reasons=['no_compatible_curated_evidence'])
    if len({(e.property.quantity.si_value,e.property.quantity.basis) for e in found})>1:return MatchResult(status='conflict',reasons=['incompatible_values'],candidates=found)
    return MatchResult(status='matched',candidates=found)
