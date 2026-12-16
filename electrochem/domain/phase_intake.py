"""Stage 4B: offline exact-condition experimental intake, not source authentication."""
from dataclasses import dataclass, field
import hashlib, json
from .schemas import Record, Source, Basis, Applicability, UNITS
from .morphology import AssessmentRequest, State, Observation, assess, feed_hash

@dataclass(kw_only=True)
class ExperimentalRecord(Record):
    revision: str = '4B.1'
    record_id: str
    source: Source
    experiment: AssessmentRequest
    limitations: list[str] = field(default_factory=list)
    def __post_init__(self):
        super().__post_init__()
        if self.revision != '4B.1' or not all(x.strip() for x in (self.record_id,self.source.source_id,self.source.locator,self.source.method,self.source.version)):
            raise ValueError('missing record provenance or unsupported revision')

@dataclass(kw_only=True)
class IntakeResult(Record):
    status: str
    reasons: list[str]
    raw_json: str
    record: ExperimentalRecord|None = None
    source_authenticated: bool = False
    solver_authorized: bool = False
    def __post_init__(self):
        super().__post_init__()
        if self.status not in ('assessed','unresolved','conflicting','out_of_scope') or self.source_authenticated or self.solver_authorized:
            raise ValueError('invalid intake result')

def digest(record):
    return hashlib.sha256(record.to_json().encode()).hexdigest()

def _strict_json(raw):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d: raise ValueError('duplicate JSON key: '+k)
            d[k]=v
        return d
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite JSON')))

def import_evidence(raw_json, target, *, reviewed_hashes=()):
    """Review hashes are explicit caller attestations, not authenticated approvals.
    No registry, range matching, or solver authorization. Raw input is retained.
    """
    record=None
    def result(status,*reasons):
        return IntakeResult(status=status,reasons=list(reasons),raw_json=raw_json,record=record)
    try:
        record=ExperimentalRecord.from_dict(_strict_json(raw_json))
        target=AssessmentRequest.from_json(target.to_json())
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
        return result('unresolved','invalid_import:'+str(exc))
    r=record.experiment
    for f in (r,target):
        if not f.feed or any(c.amount.basis==Basis.UNKNOWN for c in f.feed):
            return result('unresolved','missing_feed_or_basis')
        qs=[c.amount for c in f.feed]
        if any(q.basis not in (Basis.MASS,Basis.VOLUME,Basis.MOLE) or q.si_units!='1' for q in qs) or len({q.basis for q in qs})!=1 or abs(sum(q.si_value for q in qs)-1)>1e-6:
            return result('unresolved','unsupported_or_incomplete_feed_fractions')
        if f.conditions is None: return result('unresolved','missing_conditions')
    if feed_hash(r)!=feed_hash(target) or r.conditions.to_json()!=target.conditions.to_json():
        return result('out_of_scope','formulation_or_conditions_mismatch')
    if digest(record) not in reviewed_hashes:
        return result('unresolved','explicit_record_review_required')
    observations=r.phase_count+r.morphology+[p.fraction for p in r.phases]
    if any(o.state==State.CONFLICTING for o in observations): return result('conflicting','explicit_observation_conflict')
    if any(o.state==State.OUT_OF_SCOPE for o in observations): return result('out_of_scope','observation_out_of_scope')
    for o in observations:
        if o.state!=State.KNOWN: continue
        if o.conditions.to_json()!=r.conditions.to_json() or o.applicability not in (Applicability.TARGET,Applicability.MATCHED):
            return result('out_of_scope','observation_conditions_or_applicability_mismatch')
    a=assess(r)
    if a.phase_count.state==State.CONFLICTING or a.morphology.state==State.CONFLICTING:
        return result('conflicting',*a.reasons)
    if a.status!='assessed': return result('unresolved',*a.reasons)
    if not r.phases or any(p.fraction.state!=State.KNOWN for p in r.phases):
        return result('unresolved','missing_observed_phase_fractions')
    for p in r.phases:
        o=p.fraction
        if o.source.method not in ('direct_phase_fraction_measurement',): return result('unresolved','unsupported_phase_fraction_method')
        if o.uncertainty.kind=='interval':
            _,m,b=UNITS[o.quantity.units]
            if not 0<=o.uncertainty.lower*m+b<=o.uncertainty.upper*m+b<=1: return result('unresolved','invalid_fraction_uncertainty')
    return result('assessed','caller_review_attested_not_authenticated','phase_count_morphology_and_fractions_only')

def qualify_batch(raw_records,target,*,reviewed_hashes=()):
    """Return individual results and conservative aggregate status; never select evidence."""
    results=[import_evidence(raw,target,reviewed_hashes=reviewed_hashes) for raw in raw_records]
    if not results: return 'unresolved', ['no_records'], results
    if any(r.status=='conflicting' for r in results): return 'conflicting',['record_conflict'],results
    signatures=set()
    for x in results:
        if x.status=='assessed':
            a=assess(x.record.experiment)
            signatures.add((a.phase_count.quantity.si_value,a.morphology.label,tuple(sorted((p.phase_id,p.fraction.quantity.basis.value,p.fraction.quantity.si_value) for p in x.record.experiment.phases))))
    if len(signatures)>1: return 'conflicting',['incompatible_reviewed_records'],results
    if all(x.status=='assessed' for x in results): return 'assessed',['caller_review_attested_not_authenticated'],results
    if all(x.status=='out_of_scope' for x in results): return 'out_of_scope',['no_in_scope_records'],results
    return 'unresolved',['one_or_more_records_not_qualified'],results
