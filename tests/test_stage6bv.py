from dataclasses import replace,asdict
import pytest
from test_stage6b import item,F
from electrochem.provenance_registry import Registry
from electrochem.provenance_registry_v2.gate import *

def artifact(root,name,data=b'x'):
    (root/name).write_bytes(data); return Artifact(name,name,digest(data))
@pytest.mark.parametrize('kind',['correct','wrong','missing','malformed','traversal','symlink','duplicate','directory'])
def test_artifacts(tmp_path,kind):
    a=artifact(tmp_path,'x'); expected='VERIFIED'; items=[a]
    if kind=='wrong': items=[replace(a,sha256=digest(b'y'))]; expected='HASH_MISMATCH'
    if kind=='missing': items=[replace(a,path='absent')]; expected='MISSING'
    if kind=='malformed': items=[replace(a,sha256='bad')]; expected='MALFORMED_HASH'
    if kind=='traversal': items=[replace(a,path='../x')]; expected='PATH_ESCAPE'
    if kind=='symlink': (tmp_path/'link').symlink_to('/etc/passwd'); items=[replace(a,path='link')]; expected='UNREADABLE_OR_SYMLINK'
    if kind=='duplicate': items=[a,replace(a,id='other',path='./x')]; expected='DUPLICATE_ARTIFACT'
    if kind=='directory': (tmp_path/'dir').mkdir(); items=[replace(a,path='dir')]; expected='UNREADABLE_OR_SYMLINK'
    assert all(r['status']==expected for r in verify_artifacts(tmp_path,items))

def fixture(root):
    a=artifact(root,'v.csv'); d=item('v',sha256=a.sha256)
    def review(name):
        p=Protocol('1',Artifact(name,name,'0'*64),('v',),('current',),('A',),'waveform',{'error':.1},'declared uncertainty','no exclusions','2025-01-01T00:00:00Z','fixture reviewer','no declared conflicts')
        payload=asdict(p); payload.pop('artifact'); return replace(p,artifact=artifact(root,name,canonical(payload)))
    p,q=review('protocol'),review('policy'); bindings={k:artifact(root,k) for k in ('solver_source','configuration','parameters')}; bindings.update(protocol=p.artifact,policy=q.artifact)
    f=v1.Fingerprints(**{k:a.sha256 for k,a in bindings.items()})
    return Registry((d,)),dict(root=root,current=f,frozen=f,bindings=bindings,protocol=p,policy=q,acquisition='2025-02-01T00:00:00Z')
def test_candidate(tmp_path):
    r,k=fixture(tmp_path); d=assess(r,['v'],**k); assert d['status']=='VALIDATION_CANDIDATE' and d['experimental_validity']=='NOT_VALIDATED'
@pytest.mark.parametrize('field',['solver_source','configuration','parameters','protocol','policy'])
def test_changed(tmp_path,field):
    r,k=fixture(tmp_path); prior=assess(r,['v'],**k); k['current']=replace(k['current'],**{field:digest(b'changed')}); assert assess(r,['v'],prior=prior,**k)['status']=='INSUFFICIENT_PROVENANCE'
@pytest.mark.parametrize('kind',['missing','modified','postdated','policy'])
def test_protocol(tmp_path,kind):
    r,k=fixture(tmp_path)
    if kind=='missing': k['protocol']=None
    if kind=='modified': (tmp_path/'protocol').write_text('changed')
    if kind=='postdated': k['acquisition']='2024-01-01T00:00:00Z'
    if kind=='policy': k['policy']=None
    assert assess(r,['v'],**k)['status']=='INSUFFICIENT_PROVENANCE'
@pytest.mark.parametrize('field',['source_family','campaign','batch','experiment'])
@pytest.mark.parametrize('status',['confirmed','possible','conflict'])
def test_alias(tmp_path,field,status):
    r,k=fixture(tmp_path); a=artifact(tmp_path,'c.csv',b'c'); c=item('c','calibration',sha256=a.sha256); r=Registry(r.datasets+(c,)); alias=Alias(field,'v','c',status,'fixture evidence','fixture review'); d=assess(r,['v'],aliases=[alias],**k); assert d['status']==('BLOCKED_LINEAGE' if status=='confirmed' else 'INSUFFICIENT_PROVENANCE')
@pytest.mark.parametrize('field',['source_family','campaign','batch','experiment'])
def test_missing_identity(tmp_path,field):
    r,k=fixture(tmp_path); r=Registry((replace(r.datasets[0],**{field:None}),)); assert assess(r,['v'],**k)['status']=='INSUFFICIENT_PROVENANCE'
def test_derivative(tmp_path):
    r,k=fixture(tmp_path); a=artifact(tmp_path,'c.csv',b'c'); c=item('c','calibration',sha256=a.sha256); r=Registry((replace(r.datasets[0],parents=('c',),transformations=('resample',)),c)); d=assess(r,['v'],**k); assert d['status']=='BLOCKED_LINEAGE' and ('v','c') in d['lineage_paths']
@pytest.mark.parametrize('kind',['edit','delete','reorder','link','tail','malformed'])
def test_history(tmp_path,kind):
    r,k=fixture(tmp_path); d=assess(r,['v'],**k); h=[]
    for i in range(3): h.append(append_event(h,d,'2025-03-01T00:00:00Z','fixture','not authenticated'))
    cp=verify_history(h)['checkpoint']; assert verify_history(h,cp)['valid']
    if kind=='edit': h[0]['decision']['status']='changed'
    if kind=='delete': del h[1]
    if kind=='reorder': h.reverse()
    if kind=='link': h[1]['prior_hash']='0'*64
    if kind=='tail': h.pop()
    if kind=='malformed': h[0]=None
    assert not verify_history(h,cp)['valid']
@pytest.mark.parametrize('role',['synthetic','calibration','literature replay','numerical verification'])
def test_roles(tmp_path,role):
    r,k=fixture(tmp_path); r=Registry((replace(r.datasets[0],role=role),)); assert assess(r,['v'],**k)['experimental_validity']=='NOT_VALIDATED'
def test_retire(tmp_path):
    r,k=fixture(tmp_path); new=retire(r,'v','equations','fixture','fixture','equation change'); assert assess(new,['v'],**k)['status']=='CALIBRATION_ONLY'; assert r.datasets[0].role=='validation candidate'
