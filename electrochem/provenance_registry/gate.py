"""Version 1 conservative experimental intake. Positive validation is disabled."""
from dataclasses import dataclass, field, asdict, replace
from pathlib import Path
import hashlib, json, re
from typing import Optional

VERSION='experimental.provenance.1'
ROLES={'synthetic','numerical verification','literature replay','calibration','validation candidate','blind holdout','insufficient provenance'}
USES={'estimation','tuning','model selection','threshold selection','calibration'}
def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def sha(value):
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{64}',value): raise ValueError('invalid SHA-256')
def present(v): return isinstance(v,str) and bool(v.strip()) and v.strip().lower() not in {'unknown','unresolved','n/a','none'}
def source_fingerprint(root):
    root=Path(root)
    files={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root/'electrochem').rglob('*.py'))}
    if not files: raise ValueError('empty source tree')
    return fingerprint({'version':VERSION,'files':files})
@dataclass(frozen=True)
class Fingerprints:
    solver_source: str
    configuration: str
    parameters: str
    protocol: str
    policy: str
    version: str=VERSION
    def __post_init__(self):
        if self.version!=VERSION: raise ValueError('fingerprint version')
        for k,v in asdict(self).items():
            if k!='version': sha(v)
@dataclass(frozen=True)
class Dataset:
    id: str
    path: str
    sha256: str
    role: str
    source_family: Optional[str]=None
    campaign: Optional[str]=None
    batch: Optional[str]=None
    laboratory: Optional[str]=None
    instrument: Optional[str]=None
    experiment: Optional[str]=None
    chemistry: Optional[str]=None
    publication: Optional[str]=None
    parents: tuple[str,...]=()
    transformations: tuple[str,...]=()
    origin: str='unknown'
    metadata: dict=field(default_factory=dict)
    def __post_init__(self):
        sha(self.sha256)
        if not present(self.id) or not present(self.path) or self.role not in ROLES: raise ValueError('invalid dataset')
        if self.origin not in {'unknown','experimental','synthetic','generated','literature'}: raise ValueError('origin')
        for k in ('parents','transformations'):
            v=getattr(self,k)
            if not isinstance(v,(tuple,list)) or not all(present(x) for x in v): raise ValueError(k)
            object.__setattr__(self,k,tuple(v))
        if not isinstance(self.metadata,dict): raise ValueError('metadata')
@dataclass(frozen=True)
class Dependency:
    dataset_id: str
    parameter: str
    use: str
    method: str
    evidence: str
    def __post_init__(self):
        if self.use not in USES or not all(present(x) for x in (self.dataset_id,self.parameter,self.method,self.evidence)): raise ValueError('dependency')
@dataclass(frozen=True)
class Registry:
    datasets: tuple[Dataset,...]
    dependencies: tuple[Dependency,...]=()
    version: str=VERSION
    def __post_init__(self):
        if self.version!=VERSION: raise ValueError('registry version')
        object.__setattr__(self,'datasets',tuple(self.datasets)); object.__setattr__(self,'dependencies',tuple(self.dependencies))
        ids=[d.id for d in self.datasets]
        if len(set(ids))!=len(ids): raise ValueError('duplicate dataset ID')
        if any(d.dataset_id not in ids for d in self.dependencies): raise ValueError('unknown dependency')

def load_registry(path):
    p=json.loads(Path(path).read_text()); return Registry(tuple(Dataset(**d) for d in p['datasets']),tuple(Dependency(**d) for d in p['dependencies']),p['version'])
def retire(registry,dataset_id,parameter,method,evidence,use='tuning'):
    if dataset_id not in {d.id for d in registry.datasets}: raise ValueError('unknown dataset')
    return Registry(tuple(replace(d,role='calibration') if d.id==dataset_id else d for d in registry.datasets),registry.dependencies+(Dependency(dataset_id,parameter,use,method,evidence),))

def assess(registry, targets=(), *, current=None, frozen=None, prior=None):
    """Metadata-only. Candidate is not validated; no positive status exists in v1."""
    by={d.id:d for d in registry.datasets}; targets=tuple(targets)
    dev={d.id for d in registry.datasets if d.role in {'calibration','literature replay'}}|{d.dataset_id for d in registry.dependencies}
    def closure(i,stack=()):
        if i in stack or i not in by: raise ValueError('missing or cyclic parent: '+i)
        return {i}.union(*(closure(p,stack+(i,)) for p in by[i].parents))
    checks=[]; reasons=[]; status='NOT_VALIDATED'; evidence=set(targets)
    matches={k:current is not None and frozen is not None and getattr(current,k)==getattr(frozen,k) for k in ('solver_source','configuration','parameters','protocol','policy','version')}
    snapshot=fingerprint(asdict(registry)); prior_match=prior is None or (prior.get('registry_sha256')==snapshot and prior.get('fingerprints')==(asdict(current) if current else None) and prior.get('targets')==list(targets))
    try:
        for i in targets:
            t=by[i]; ancestors=closure(i); evidence.update(ancestors)
            if t.role=='calibration' or i in {d.dataset_id for d in registry.dependencies}: checks.append({'target':i,'status':'CALIBRATION_ONLY'}); continue
            if t.role not in {'validation candidate','blind holdout'}: checks.append({'target':i,'status':'NOT_VALIDATED','role':t.role}); continue
            # All ancestor identities are inherited, never overridden by a derivative.
            fields=('source_family','campaign','batch','experiment','sha256')
            overlap=[]; incomplete=[]
            for a in ancestors:
                x=by[a]
                if not all(present(getattr(x,k)) for k in ('source_family','campaign','batch','laboratory','instrument','experiment','chemistry')): incomplete.append(a)
                if x.parents and not x.transformations: incomplete.append(a)
                if x.origin not in {'experimental','synthetic'}: incomplete.append(a)
                if x.role in {'synthetic','numerical verification','literature replay','calibration','insufficient provenance'}: overlap.append({'ancestor':a,'field':'role'})
            for j in sorted(dev):
                ds=closure(j)
                for a in sorted(ancestors):
                    for b in sorted(ds):
                        x,y=by[a],by[b]
                        for k in fields:
                            v=getattr(x,k)
                            if present(v) and v==getattr(y,k): overlap.append({'target_ancestor':a,'development_ancestor':b,'field':k})
                        if a==b: overlap.append({'target_ancestor':a,'development_ancestor':b,'field':'parent'})
                if any(by[b].origin in {'experimental','unknown','literature'} and not all(present(getattr(by[b],k)) for k in ('source_family','campaign','batch')) for b in ds): incomplete.append(j)
            if overlap: state='BLOCKED_LINEAGE'; evidence.update(o.get('development_ancestor',i) for o in overlap)
            elif incomplete or not t.metadata.get('measured_quantities') or not t.metadata.get('conditions') or not t.metadata.get('cell_setup'): state='INSUFFICIENT_PROVENANCE'
            else: state='VALIDATION_CANDIDATE'
            checks.append({'target':i,'status':state,'overlap':overlap,'incomplete':sorted(set(incomplete)),'ancestors':sorted(ancestors)})
        for s in ('BLOCKED_LINEAGE','INSUFFICIENT_PROVENANCE','CALIBRATION_ONLY','NOT_VALIDATED','VALIDATION_CANDIDATE'):
            if any(c['status']==s for c in checks): status=s; break
    except (KeyError,ValueError) as e: status='INSUFFICIENT_PROVENANCE'; reasons.append(str(e))
    if not all(matches.values()) or not prior_match:
        reasons.append('Missing or changed frozen fingerprints or prior assessment; no qualification carried forward.')
        if status=='VALIDATION_CANDIDATE': status='INSUFFICIENT_PROVENANCE'
    reasons.append('Positive experimental validation disabled in version 1; independent accession, protocol, acceptance results and review required.')
    return dict(version=VERSION,status=status,experimental_validity='NOT_VALIDATED',numerical_screening='NOT_ASSESSED',physical_applicability='NOT_ASSESSED',solver_execution='NOT_RUN',overall_readiness='EXPLORATORY_ONLY',reasons=reasons,evidence_ids=sorted(evidence),lineage_checks=checks,fingerprint_matches=matches,prior_match=prior_match,registry_sha256=snapshot,fingerprints=asdict(current) if current else None,targets=list(targets))
