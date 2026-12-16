"""Bounded offline qualification. No production approvals are shipped."""
from dataclasses import dataclass, field
import hashlib, json
from .contracts import PropertyKind as K, PropertyRequest
from ..domain.schemas import Record, Source, ParameterRecord, ParameterBundle, PhaseAssessment, Basis, Evidence, Applicability

ROUTE='alpha_single_bulk_linear_face_manual_background_off'
# Exact configuration binding is deliberately narrower than a general route classifier.
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
ALPHA_HASH='e6617a2f17ebe664e34d085c6cdef1e5213a841d026d191a23ebd049abbd20da'
COMMON={'formulation':None,'temperature':'K','loading':'mol/m3','environment':None}
RULES={K.PHASE:(COMMON,None), K.DIFFUSIVITY:(COMMON,'m2/s'), K.PARTITION:({**COMMON,'reference_environment':None},'1'), K.EXCHANGE:({**COMMON,'reference_environment':None,'partition':'1'},'1/s'), K.CONDUCTIVITY:(COMMON,'S/m'), K.FORMAL_POTENTIAL:({**COMMON,'reaction':None,'reference_electrode':None},'V'), K.KINETICS:({**COMMON,'reaction':None,'electrode_material':None},'m/s')}
@dataclass(kw_only=True)
class Identity(Record):
    chemical_id:str
    source:Source
    state:str='user_entered'
    def __post_init__(self):
        super().__post_init__()
        if self.state not in ('user_entered','user_confirmed','registry_confirmed'): raise ValueError('identity state')
@dataclass(kw_only=True)
class Candidate(Record):
    request:PropertyRequest
    identity:Identity
    configuration_hash:str
    dependency_hash:str
    source:Source
    property:ParameterRecord
    phase:PhaseAssessment|None=None
@dataclass(kw_only=True)
class Outcome(Record):
    status:str
    reasons:list[str]=field(default_factory=list)
    candidates:list[Candidate]=field(default_factory=list)

def sourced(s): return s is not None and all(x.strip() for x in (s.source_id,s.locator,s.method,s.version))
def qualified(p): return p.active and not p.conflicts and p.evidence in (Evidence.MEASURED,Evidence.LITERATURE) and p.applicability in (Applicability.TARGET,Applicability.MATCHED) and sourced(p.source)
def _match(config, route, request, identity, bundle, records, approved_identities, approved_records):
    # Private qualification harness: approvals are exact serialized record digests, not caller flags.
    q=PropertyRequest.from_json(request.to_json()); i=Identity.from_json(identity.to_json()); b=ParameterBundle.from_json(bundle.to_json())
    def no(reason):return Outcome(status='unresolved',reasons=[reason])
    if route!=ROUTE or digest(config)!=ALPHA_HASH:return no('scope_not_qualified')
    if i.state!='registry_confirmed' or not i.chemical_id.strip() or i.chemical_id!=q.chemical_id or not sourced(i.source) or digest(i.to_dict()) not in approved_identities:return no('identity_not_registry_approved')
    if q.basis!=Basis.MIXTURE:return no('basis_unknown_or_incompatible')
    if q.environment!='bulk' or (q.kind in (K.PARTITION,K.EXCHANGE) and q.reference_environment!='bulk'):return no('environment_mismatch')
    rules,unit=RULES[q.kind]; by={p.name:p for p in b.parameters}
    if set(q.dependency_ids)!=set(rules):return no('dependency_map_incomplete')
    for name,u in rules.items():
        p=by.get(name)
        if p is None or not qualified(p):return no('dependency_not_qualified:'+name)
        if u is None:
            if not p.categorical_value:return no('dependency_type:'+name)
        elif p.quantity is None or p.quantity.si_units!=u or p.quantity.basis!=(Basis.MIXTURE if name=='loading' else Basis.NONE) or p.quantity.si_value<=0:return no('dependency_dimension_or_basis:'+name)
    expected={'temperature':config['electrolyte']['temperature_K'],'loading':1000*config['electrolyte']['redox_concentration_M']}
    if any(by[k].quantity.si_value!=v for k,v in expected.items()):return no('dependency_conditions_mismatch')
    if by['environment'].categorical_value!='bulk':return no('environment_dependency_mismatch')
    if 'reference_environment' in rules and by['reference_environment'].categorical_value!='bulk':return no('reference_environment_mismatch')
    if 'electrode_material' in rules and by['electrode_material'].categorical_value!=config['electrode']['material']:return no('electrode_mismatch')
    if 'reference_electrode' in rules and by['reference_electrode'].categorical_value!=config['cv']['reference_electrode']:return no('reference_electrode_mismatch')
    dh=digest({k:by[k].to_dict() for k in rules}); found=[]
    for raw in records:
        e=Candidate.from_json(raw.to_json()); p=e.property
        if digest(e.to_dict()) not in approved_records or e.request.to_json()!=q.to_json() or e.identity.to_json()!=i.to_json() or e.configuration_hash!=ALPHA_HASH or e.dependency_hash!=dh or not sourced(e.source) or not qualified(p) or p.name!=q.target_id or p.chemical_id!=q.chemical_id:continue
        if unit is None:
            if p.quantity is not None or p.categorical_value!='phase_assessment' or e.phase is None or e.phase.macroscopic_phase_count is None or not sourced(e.phase.source):continue
        else:
            if e.phase is not None or p.quantity is None or p.quantity.si_units!=unit or p.quantity.basis!=Basis.NONE:continue
            vals=[p.quantity.si_value]; bounds=p.normalized_uncertainty()
            if bounds:vals.extend(bounds.values())
            if q.kind not in (K.FORMAL_POTENTIAL,K.EXCHANGE) and min(vals)<=0:continue
            if q.kind==K.EXCHANGE and min(vals)<0:continue
        found.append(e)
    found.sort(key=lambda e:e.to_json())
    if not found:return no('no_approved_compatible_evidence')
    values={digest(e.phase.to_dict()) if e.phase else str(e.property.quantity.si_value) for e in found}
    return Outcome(status='conflict' if len(values)>1 else 'matched',candidates=found,reasons=['incompatible_values'] if len(values)>1 else [])

def match_production(config,route,request,identity,bundle):
    # No approved registry exists. Never accept caller-supplied approvals or records.
    return _match(config,route,request,identity,bundle,(),frozenset(),frozenset())
