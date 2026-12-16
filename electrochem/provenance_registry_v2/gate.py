from dataclasses import dataclass, asdict
from pathlib import Path, PurePosixPath
from datetime import datetime
import hashlib, json, os, stat
from electrochem.provenance_registry import gate as v1
VERSION='experimental.provenance.2'
FIELDS=('source_family','publication','laboratory','campaign','batch','experiment','raw_accession','derivative')
def digest(b): return hashlib.sha256(b).hexdigest()
def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def hash_record(x): return digest(canonical(x))
@dataclass(frozen=True)
class Artifact:
    id: str
    path: str
    sha256: str

def verify_artifacts(root, artifacts):
    root=Path(root).resolve(strict=True); artifacts=list(artifacts); out=[]
    paths=[]
    for a in artifacts:
        p=PurePosixPath(a.path)
        paths.append(p.as_posix())
    for a,key in zip(artifacts,paths):
        r=dict(artifact_id=a.id,path=a.path,expected=a.sha256,observed=None,status='VERIFIED')
        try:
            v1.sha(a.sha256)
        except ValueError: r['status']='MALFORMED_HASH'
        else:
            p=PurePosixPath(a.path)
            if not a.path or p.is_absolute() or '..' in p.parts or '\\' in a.path or ':' in a.path: r['status']='PATH_ESCAPE'
            elif paths.count(key)>1 or sum(x.id==a.id for x in artifacts)>1: r['status']='DUPLICATE_ARTIFACT'
            else:
                # Reject all symlinks; descriptor-relative traversal prevents symlink swaps.
                fd=None
                try:
                    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
                    for i,part in enumerate(p.parts):
                        flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
                        if i<len(p.parts)-1: flags|=os.O_DIRECTORY
                        new=os.open(part,flags,dir_fd=fd); os.close(fd); fd=new
                    if not stat.S_ISREG(os.fstat(fd).st_mode): raise OSError('not regular file')
                    h=hashlib.sha256()
                    while b:=os.read(fd,1024*1024): h.update(b)
                    r['observed']=h.hexdigest(); r['status']='VERIFIED' if r['observed']==a.sha256 else 'HASH_MISMATCH'
                except FileNotFoundError: r['status']='MISSING'
                except OSError as e: r['status']='UNREADABLE_OR_SYMLINK'; r['detail']=str(e)
                finally:
                    if fd is not None: os.close(fd)
        out.append(r)
    return out
@dataclass(frozen=True)
class Alias:
    kind: str
    left: str
    right: str
    status: str
    evidence: str
    review: str
    def __post_init__(self):
        if self.kind not in FIELDS or self.status not in ('confirmed','possible','conflict') or not all(v1.present(x) for x in (self.left,self.right,self.evidence,self.review)): raise ValueError('invalid alias review')
@dataclass(frozen=True)
class Protocol:
    version: str
    artifact: Artifact
    scope: tuple[str,...]
    quantities: tuple[str,...]
    units: tuple[str,...]
    method: str
    thresholds: dict
    uncertainty: str
    exclusions: str
    freeze_time: str
    reviewer: str
    conflicts: str

def time(s):
    d=datetime.fromisoformat(s.replace('Z','+00:00'))
    if d.tzinfo is None: raise ValueError('timezone required')
    return d

def protocol_check(root, record, acquisition, targets, expected):
    if record is None: return {'eligible':False,'reason':'missing freeze'}
    checks=verify_artifacts(root,[record.artifact]); reasons=[]
    try:
        if time(record.freeze_time)>=time(acquisition): reasons.append('postdated freeze')
        if not all(v1.present(x) for x in (record.version,record.method,record.uncertainty,record.exclusions,record.reviewer,record.conflicts)): reasons.append('missing declaration')
        if not record.quantities or len(record.quantities)!=len(record.units) or not all(v1.present(x) for x in (*record.quantities,*record.units)) or not record.thresholds or not set(targets)<=set(record.scope): reasons.append('incomplete scope or criteria')
        if record.artifact.sha256!=expected: reasons.append('fingerprint mismatch')
        # Bind review metadata to actual frozen JSON bytes, excluding the artifact locator.
        payload=asdict(record); payload.pop('artifact')
        if digest(canonical(payload))!=record.artifact.sha256: reasons.append('review metadata not bound to artifact')
    except (ValueError,TypeError,AttributeError): reasons.append('invalid freeze or metadata')
    return dict(eligible=not reasons and all(x['status']=='VERIFIED' for x in checks),reasons=reasons,artifacts=checks,review_authenticated=False)

def assess(registry, targets=(), *, root, aliases=(), current=None,frozen=None,bindings=None,protocol=None,policy=None,acquisition=None,prior=None):
    targets=tuple(targets); aliases=tuple(aliases); base=v1.assess(registry,targets,current=current,frozen=frozen)
    by={d.id:d for d in registry.datasets}; dev={d.id for d in registry.datasets if d.role in ('calibration','literature replay')}|{d.dataset_id for d in registry.dependencies}
    def lineage(i,trail=()):
        if i in trail or i not in by: raise ValueError('invalid parent lineage')
        return [(i,trail+(i,))]+[x for p in by[i].parents for x in lineage(p,trail+(i,))]
    def val(d,k): return getattr(d,k,None) if k not in ('raw_accession','derivative') else d.metadata.get(k)
    def expand(k,x):
        s={x}; changed=True
        while changed:
            old=len(s)
            for a in aliases:
                if a.kind==k and a.status=='confirmed' and ({a.left,a.right}&s): s.update((a.left,a.right))
            changed=len(s)!=old
        return s
    overlaps=[]; unresolved=[]; relevant=set(); paths=[]
    try:
        for i in targets:
            for a,ap in lineage(i):
                relevant.add(a); paths.append(ap)
                for j in sorted(dev):
                    for b,bp in lineage(j):
                        relevant.add(b)
                        for k in FIELDS:
                            x,y=val(by[a],k),val(by[b],k)
                            if not v1.present(x) or not v1.present(y): continue
                            xs,ys=expand(k,x),expand(k,y)
                            if k!='laboratory' and xs&ys: overlaps.append(dict(field=k,target_path=ap,development_path=bp,identities=sorted(xs&ys)))
                            for al in aliases:
                                if al.kind==k and al.status!='confirmed' and ({al.left,al.right}&(xs|ys)): unresolved.append(asdict(al))
                for al in aliases:
                    x=val(by[a],al.kind)
                    if v1.present(x) and al.status!='confirmed' and expand(al.kind,x)&{al.left,al.right}: unresolved.append(asdict(al))
    except ValueError as e: unresolved.append({'error':str(e)})
    artifacts=verify_artifacts(root,[Artifact(i,by[i].path,by[i].sha256) for i in sorted(relevant)])
    binding_checks={}
    for k in ('solver_source','configuration','parameters','protocol','policy'):
        a=(bindings or {}).get(k); expected=getattr(current,k,None)
        binding_checks[k]=dict(declared=expected,verified=False)
        if a:
            result=verify_artifacts(root,[a])[0]; binding_checks[k].update(artifact=result,verified=result['status']=='VERIFIED' and a.sha256==expected)
    pc=protocol_check(root,protocol,acquisition,targets,getattr(current,'protocol',None)); ac=protocol_check(root,policy,acquisition,targets,getattr(current,'policy',None))
    snapshot=hash_record({'version':VERSION,'registry':asdict(registry),'aliases':[asdict(a) for a in aliases]})
    prior_match=prior is None or (prior.get('snapshot_sha256')==snapshot and prior.get('fingerprints')==base['fingerprints'] and prior.get('targets')==list(targets))
    status=base['status']; reasons=list(base['reasons'])
    if status=='VALIDATION_CANDIDATE':
        if overlaps: status='BLOCKED_LINEAGE'
        elif unresolved or not all(x['status']=='VERIFIED' for x in artifacts) or not all(x['verified'] for x in binding_checks.values()) or not pc['eligible'] or not ac['eligible'] or not prior_match: status='INSUFFICIENT_PROVENANCE'
    reasons.append('Positive authorization disabled; declarations and byte checks are not authenticated provenance.')
    if overlaps: reasons.append('Canonical lineage overlap')
    if unresolved: reasons.append('Unresolved identity review')
    return dict(base,version=VERSION,status=status,reasons=reasons,snapshot_sha256=snapshot,artifact_checks=artifacts,artifact_fingerprint_checks=binding_checks,protocol_checks={'protocol':pc,'policy':ac},canonical_overlaps=overlaps,unresolved_aliases=unresolved,lineage_paths=paths,prior_match=prior_match,evidence_ids=sorted(set(base['evidence_ids'])|relevant))

def retire(registry,dataset_id,parameter,method,evidence,use='tuning'):
    return v1.retire(registry,dataset_id,parameter,method,evidence,'model selection' if use=='equation change' else use)

def append_event(history,decision,timestamp,reviewer,declaration):
    if not verify_history(history)['valid']: raise ValueError('invalid prior history')
    time(timestamp)
    if not v1.present(reviewer) or not v1.present(declaration): raise ValueError('missing declaration')
    body=dict(version=VERSION,sequence=len(history)+1,prior_hash=history[-1]['hash'] if history else None,timestamp=timestamp,decision=decision,reviewer=reviewer,declaration=declaration)
    return json.loads(canonical(body|{'hash':hash_record(body)}))

def verify_history(history,checkpoint=None):
    prior=None; errors=[]
    for i,e in enumerate(history,1):
        try:
            if set(e)!={'version','sequence','prior_hash','timestamp','decision','reviewer','declaration','hash'} or e['version']!=VERSION or type(e['sequence']) is not int or e['sequence']!=i or e['prior_hash']!=prior or hash_record({k:v for k,v in e.items() if k!='hash'})!=e['hash'] or not isinstance(e['decision'],dict) or not v1.present(e['reviewer']) or not v1.present(e['declaration']): raise ValueError('invalid event')
            time(e['timestamp']); prior=e['hash']
        except (ValueError,TypeError,KeyError,AttributeError): errors.append(i)
    actual={'count':len(history),'head':prior}
    return dict(valid=not errors and (checkpoint is None or checkpoint==actual),errors=errors,checkpoint=actual,externally_anchored=False)
